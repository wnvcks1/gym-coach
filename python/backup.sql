-- 헬스앱 기록 백업. 기존 Supabase 프로젝트에 gym_ 이름으로만 추가하고 다른 표는 건드리지 않음.
-- 가입·로그인 없음. 폰과 PC 가 각자 무작위 열쇠를 갖고, 서버에는 그 해시와 승인 여부만 있음.
-- 표에는 아무 권한도 주지 않음. 아래 함수로만 드나들고, 함수는 승인된 열쇠(x-gym-key 헤더)만 받음.
-- 백업 줄은 덧붙이기만 함: 고치거나 지우는 함수가 없어 잘못 올려도 옛 값이 남음.
-- 되돌리기: gym_devices, gym_items 표와 gym_ 로 시작하는 함수 6개를 없애면 됨

create table public.gym_devices (
  id bigint generated always as identity primary key,
  role text not null check (role in ('phone', 'pc')),
  key_hash text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  code text,                                   -- 폰 화면에 뜨는 연결 번호. 승인되면 비움
  approved boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.gym_items (
  n bigint generated always as identity primary key,
  kind text not null check (kind in ('profile', 'log', 'photo')),
  id text not null check (length(id) between 1 and 80),
  data jsonb not null,
  at timestamptz not null default now()
);
create index gym_items_latest on public.gym_items (kind, id, n desc);

alter table public.gym_devices enable row level security;
alter table public.gym_items enable row level security;
revoke all on public.gym_devices, public.gym_items from anon, authenticated;

-- 이 요청이 누구인지: 'phone' | 'pc' | null(열쇠 없음·틀림·승인 전)
create function public.gym_role() returns text
language sql stable security definer set search_path = '' as
$$ select d.role from public.gym_devices d
   where d.approved and d.key_hash = (
     select encode(sha256(convert_to(h.k, 'UTF8')), 'hex')
     from (select nullif(current_setting('request.headers', true), '')::json ->> 'x-gym-key' as k) h
     where length(h.k) >= 32) $$;

-- 폰이 연결을 청함: 열쇠의 해시를 맡기고 번호 6자리를 받음. PC 가 승인하기 전에는 아무 권한도 없음. 10분에 5번까지
create function public.gym_pair_request(p_hash text) returns text
language plpgsql security definer set search_path = '' as $$
declare v_code text;
begin
  if p_hash is null or p_hash !~ '^[0-9a-f]{64}$' then raise exception 'bad hash'; end if;
  if (select count(*) from public.gym_devices where not approved and created_at > now() - interval '10 minutes') >= 5 then
    raise exception 'busy';
  end if;
  loop
    v_code := lpad(floor(random() * 1000000)::int::text, 6, '0');
    exit when not exists (select 1 from public.gym_devices where code = v_code and created_at > now() - interval '10 minutes');
  end loop;
  insert into public.gym_devices (role, key_hash, code) values ('phone', p_hash, v_code);
  return v_code;
end $$;

-- PC 만: 번호로 폰 승인. 승인했으면 true
create function public.gym_approve(p_code text) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if public.gym_role() is distinct from 'pc' then raise exception 'forbidden' using errcode = '42501'; end if;
  update public.gym_devices set approved = true, code = null
   where role = 'phone' and not approved and code = p_code and created_at > now() - interval '10 minutes';
  return found;
end $$;

-- PC 만: 연결된 폰을 전부 끊음(폰을 잃어버렸을 때). 백업은 그대로
create function public.gym_unpair() returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if public.gym_role() is distinct from 'pc' then raise exception 'forbidden' using errcode = '42501'; end if;
  update public.gym_devices set approved = false, code = null where role = 'phone' and approved;
  return found;
end $$;

-- 폰만: 백업 올리기. 마지막 값과 같으면 넘어감
create function public.gym_put(p_items jsonb) returns integer
language plpgsql security definer set search_path = '' as $$
declare v_n integer;
begin
  if public.gym_role() is distinct from 'phone' then raise exception 'forbidden' using errcode = '42501'; end if;
  if jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) > 50 or length(p_items::text) > 8000000 then raise exception 'too big'; end if;
  insert into public.gym_items (kind, id, data)
  select x ->> 'kind', x ->> 'id', x -> 'data' from jsonb_array_elements(p_items) x
   where x -> 'data' is distinct from (
     select i.data from public.gym_items i where i.kind = x ->> 'kind' and i.id = x ->> 'id' order by i.n desc limit 1);
  get diagnostics v_n = row_count;
  return v_n;
end $$;

-- 승인된 폰·PC: 항목마다 마지막 값
create function public.gym_get() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if public.gym_role() is null then raise exception 'forbidden' using errcode = '42501'; end if;
  return (select coalesce(jsonb_agg(to_jsonb(t)), '[]') from (
    select distinct on (i.kind, i.id) i.kind, i.id, i.data, i.at from public.gym_items i order by i.kind, i.id, i.n desc) t);
end $$;

revoke execute on function public.gym_role(), public.gym_pair_request(text), public.gym_approve(text), public.gym_unpair(),
  public.gym_put(jsonb), public.gym_get() from public, anon, authenticated;
grant execute on function public.gym_role(), public.gym_pair_request(text), public.gym_approve(text), public.gym_unpair(),
  public.gym_put(jsonb), public.gym_get() to anon;

-- PC 등록(1회): `python backup.py --init` 이 찍어 주는 해시를 넣음. 열쇠는 PC 밖으로 안 나감
-- insert into public.gym_devices (role, key_hash, approved) values ('pc', '<해시>', true);
