-- проверка истории изменений недвижимости
-- запускать под test_realtor
begin;
update public.property
set price = price + 100000
where property_id = (
    select min(property_id) from public.property
    where responsible_employee_id = public.current_employee_id()
);
select history_id, property_id, author_employee_id, field_name, old_value, new_value
from public.history_record
order by history_id desc;
rollback;
