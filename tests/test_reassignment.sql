-- проверка переназначения объекта руководителем
-- выполнить в подключении postgres
begin;
set local session authorization test_manager;

select property_id, address, responsible_employee_id
from public.property
where status = 'available'
order by property_id;

select employee_id, full_name
from public.employee
where role = 'realtor' and is_active = true;

-- выбрать объект без назначенных показов и активных сделок
-- call public.reassign_responsible('property', <property_id>, <employee_id>);

rollback;

-- проверка ограничения прав риелтора
select has_function_privilege(
    'test_realtor',
    'public.reassign_responsible(text,integer,integer)',
    'execute'
) as realtor_can_reassign;

select has_function_privilege(
    'test_manager',
    'public.reassign_responsible(text,integer,integer)',
    'execute'
) as manager_can_reassign;
