-- проверка назначения показа
-- запускать под test_realtor
begin;
call public.schedule_viewing(
    (select min(client_id) from public.client
     where responsible_employee_id = public.current_employee_id()),
    (select min(property_id) from public.property
     where responsible_employee_id = public.current_employee_id() and status = 'available'),
    (current_timestamp + interval '10 days')::timestamp
);
select viewing_id, client_id, property_id, employee_id, status
from public.viewing order by viewing_id desc;
rollback;
