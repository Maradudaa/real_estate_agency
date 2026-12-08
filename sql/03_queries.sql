-- 1. Поиск недвижимости в заданном районе и ценовом диапазоне
select property_id, address, district, area, room_count, price
from property
where district = 'Советский'
    and price between 5000000 and 9000000
    and status = 'available';

-- 2. Сортировка объектов недвижимости по стоимости
select
    property_id,
    address,
    district,
    area,
    room_count,
    price
from property
where status = 'available'
order by price asc;

-- 3. Список клиентов и сопровождающих их сорудников 
select c.client_id, c.full_name as client_name, c.phone as client_phone, e.full_name as employee_name, e.role as employee_role
from client c
join employee e
    on c.responsible_employee_id = e.employee_id
order by c.full_name;

-- 4. Получение информации о просмотрах с объединением нескольких таблиц
select v.viewing_id, c.full_name as client_name, p.address as property_address, e.full_name as employee_name, v.scheduled_at, v.status, v.result
from viewing v
join client c
    on v.client_id = c.client_id
join property p
    on v.property_id = p.property_id
join employee e
    on v.employee_id = e.employee_id
order by v.scheduled_at;

-- 5. Анализ стоимости объектов недвижимости 
select
    round(avg(price), 2) as average_price,
    min(price) as min_price,
    max(price) as max_price
from property;

-- 6. Определение количества объектов недвижимости по районам
select district, count(*) as property_count
from property
group by district
order by property_count desc;

-- 7. Выявление районов с наибольшим количеством объектов недвижимости
select district, count(*) as property_count
from property
group by district
having count(*) > 2
order by property_count desc;

-- 8. Поиск объектов недвижимости со стоимостью выше средней
select property_id, address, district, area, room_count, price
from property
where price > (
    select avg(price)
    from property
)
order by price desc;

-- 9. Анализ результативности сотрудников по завершённым сделкам
select e.employee_id, e.full_name as employee_name, count(d.deal_id) as deal_count, coalesce(sum(d.final_price), 0) as total_amount
from employee e
left join deal d
    on e.employee_id = d.employee_id
    and d.stage = 'closed'
    and d.result = 'successful'
group by e.employee_id, e.full_name
order by total_amount desc;

-- 10. Подбор объектов недвижимости по требованиям клиентов
select c.full_name as client_name, p.address as property_address, p.district, p.area, p.room_count, p.price
from client c
inner join client_requirement cr
    on c.client_id = cr.client_id
inner join property p
    on (cr.district is null or p.district = cr.district)
    and (cr.price_from is null or p.price >= cr.price_from)
    and (cr.price_to is null or p.price <= cr.price_to)
    and (cr.area_from is null or p.area >= cr.area_from)
    and (cr.area_to is null or p.area <= cr.area_to)
    and (cr.room_count is null or p.room_count = cr.room_count)
where p.status = 'available'
order by c.full_name, p.price;