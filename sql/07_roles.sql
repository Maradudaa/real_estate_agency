-- 07_roles.sql
-- Чистовая версия настроек ролей, прав и RLS для real_estate_agency.
-- Запускается при развёртывании БД с нуля после создания таблиц,
-- функций и процедур (включая advance_deal и reassign_responsible).
-- НЕ выполнять повторно в существующей базе: CREATE ROLE/POLICY/TABLE.
-- Учетные записи test_realtor и test_manager тестовые.

-- создание ролей
create role agency_realtor nologin nosuperuser nocreatedb nocreaterole;
create role agency_manager nologin nosuperuser nocreatedb nocreaterole;

-- создание тестовых пользователей
create role test_realtor login inherit nosuperuser nocreatedb nocreaterole;
create role test_manager login inherit nosuperuser nocreatedb nocreaterole;

grant agency_realtor to test_realtor;
grant agency_manager to test_manager;

-- настройка базовых прав
revoke create on schema public from public;
revoke all on all tables in schema public from public;
revoke execute on all routines in schema public from public;

grant usage on schema public to agency_realtor, agency_manager;

-- связь учетных записей с сотрудниками
create table public.employee_db_user (
    db_username name primary key,
    employee_id integer not null unique references public.employee(employee_id)
);

revoke all on public.employee_db_user from public;

insert into public.employee_db_user (db_username, employee_id)
select 'test_realtor', employee_id
from public.employee
where full_name = 'Иван Петров' and role = 'realtor';

insert into public.employee_db_user (db_username, employee_id)
select 'test_manager', employee_id
from public.employee
where full_name = 'Анна Соколова' and role = 'manager';

-- определение текущего сотрудника
create or replace function public.current_employee_id()
returns integer
language sql
stable
security definer
set search_path = pg_catalog, pg_temp
as $$
    select employee_id
    from public.employee_db_user
    where db_username = session_user;
$$;

revoke all on function public.current_employee_id() from public;
grant execute on function public.current_employee_id()
to agency_realtor, agency_manager;

-- права чтения
alter table public.employee enable row level security;
alter table public.owner enable row level security;
alter table public.client enable row level security;
alter table public.client_requirement enable row level security;
alter table public.property enable row level security;
alter table public.viewing enable row level security;
alter table public.deal enable row level security;
alter table public.history_record enable row level security;

grant select on
    public.employee,
    public.owner,
    public.client,
    public.client_requirement,
    public.property,
    public.viewing,
    public.deal,
    public.history_record
to agency_realtor, agency_manager;

-- rls для сотрудников
create policy realtor_employee_select on public.employee
for select to agency_realtor
using (employee_id = public.current_employee_id());

create policy manager_employee_select on public.employee
for select to agency_manager using (true);

-- rls для собственников
create policy realtor_owner_select on public.owner
for select to agency_realtor using (true);

create policy manager_owner_select on public.owner
for select to agency_manager using (true);

create policy realtor_owner_insert on public.owner
for insert to agency_realtor with check (true);

grant insert (full_name, phone, email, is_representative)
on public.owner to agency_realtor;

-- rls для клиентов
create policy realtor_client_select on public.client
for select to agency_realtor
using (responsible_employee_id = public.current_employee_id());

create policy manager_client_select on public.client
for select to agency_manager using (true);

create policy realtor_client_insert on public.client
for insert to agency_realtor
with check (responsible_employee_id = public.current_employee_id());

grant insert (responsible_employee_id, full_name, phone, email, comment)
on public.client to agency_realtor;

-- rls для требований клиентов
create policy realtor_requirement_select on public.client_requirement
for select to agency_realtor
using (
    exists (
        select 1 from public.client c
        where c.client_id = client_requirement.client_id
    )
);

create policy manager_requirement_select on public.client_requirement
for select to agency_manager using (true);

create policy realtor_requirement_insert on public.client_requirement
for insert to agency_realtor
with check (
    exists (
        select 1 from public.client c
        where c.client_id = client_requirement.client_id
          and c.responsible_employee_id = public.current_employee_id()
    )
);

create policy realtor_requirement_update on public.client_requirement
for update to agency_realtor
using (
    exists (
        select 1 from public.client c
        where c.client_id = client_requirement.client_id
          and c.responsible_employee_id = public.current_employee_id()
    )
)
with check (
    exists (
        select 1 from public.client c
        where c.client_id = client_requirement.client_id
          and c.responsible_employee_id = public.current_employee_id()
    )
);

grant insert (client_id, district, price_from, price_to, area_from, area_to, room_count)
on public.client_requirement to agency_realtor;

grant update (district, price_from, price_to, area_from, area_to, room_count)
on public.client_requirement to agency_realtor;

-- rls для недвижимости
create policy realtor_property_select on public.property
for select to agency_realtor
using (responsible_employee_id = public.current_employee_id());

create policy manager_property_select on public.property
for select to agency_manager using (true);

create policy realtor_property_insert on public.property
for insert to agency_realtor
with check (
    responsible_employee_id = public.current_employee_id()
    and status = 'available'
);

grant insert (owner_id, responsible_employee_id, address, district, area,
              room_count, floor, price, status)
on public.property to agency_realtor;

-- rls для показов
create policy realtor_viewing_select on public.viewing
for select to agency_realtor
using (employee_id = public.current_employee_id());

create policy manager_viewing_select on public.viewing
for select to agency_manager using (true);

create policy realtor_viewing_update on public.viewing
for update to agency_realtor
using (employee_id = public.current_employee_id())
with check (employee_id = public.current_employee_id());

grant update (status, result, client_decision, comment)
on public.viewing to agency_realtor;

-- rls для сделок
create policy realtor_deal_select on public.deal
for select to agency_realtor
using (employee_id = public.current_employee_id());

create policy manager_deal_select on public.deal
for select to agency_manager using (true);

-- rls для истории изменений
create policy realtor_history_select on public.history_record
for select to agency_realtor
using (
    exists (
        select 1 from public.property p
        where p.property_id = history_record.property_id
    )
    or exists (
        select 1 from public.client c
        where c.client_id = history_record.client_id
    )
    or exists (
        select 1 from public.deal d
        where d.deal_id = history_record.deal_id
    )
);

create policy manager_history_select on public.history_record
for select to agency_manager using (true);

-- права изменения клиентов
create policy realtor_client_update on public.client
for update to agency_realtor
using (responsible_employee_id = public.current_employee_id())
with check (responsible_employee_id = public.current_employee_id());

grant update (full_name, phone, email, comment)
on public.client to agency_realtor;

-- права изменения недвижимости
create policy realtor_property_update on public.property
for update to agency_realtor
using (responsible_employee_id = public.current_employee_id())
with check (responsible_employee_id = public.current_employee_id());

grant update (price) on public.property to agency_realtor;

-- права выполнения функций и процедур
grant execute on function public.find_matching_properties(integer)
to agency_realtor, agency_manager;

grant execute on procedure public.schedule_viewing(integer, integer, timestamp)
to agency_realtor;

grant execute on procedure public.open_deal(integer, integer)
to agency_realtor;

grant execute on procedure public.advance_deal(integer)
to agency_realtor;

grant execute on procedure public.close_deal(integer, numeric)
to agency_realtor;

grant execute on procedure public.cancel_deal(integer)
to agency_realtor;

-- право переназначения ответственного
revoke execute on procedure public.reassign_responsible(text, integer, integer)
from public;

grant execute on procedure public.reassign_responsible(text, integer, integer)
to agency_manager;
