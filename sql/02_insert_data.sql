begin;

-- 1. Сотрудники и собственники
insert into employee (full_name, phone, role, is_active) values
    ('Анна Соколова', '+79000000001', 'manager', true),
    ('Иван Петров', '+79000000002', 'realtor', true),
    ('Мария Волкова', '+79000000003', 'realtor', true),
    ('Дмитрий Орлов', '+79000000004', 'realtor', true),
    ('Елена Смирнова', '+79000000005', 'realtor', false);

insert into owner (full_name, phone, email, is_representative) values
    ('Ольга Морозова', '+79110000001', 'morozova@example.test', false),
    ('Алексей Кузнецов', '+79110000002', null, false),
    ('Наталья Белова', '+79110000003', 'belova@example.test', false),
    ('Сергей Федоров', '+79110000004', null, false),
    ('Ирина Павлова', '+79110000005', 'pavlova@example.test', true),
    ('Павел Никитин', '+79110000006', null, false),
    ('Татьяна Громова', '+79110000007', 'gromova@example.test', false),
    ('Андрей Лебедев', '+79110000008', null, false);

-- 2. Клиенты
insert into client (full_name, phone, email, comment, registered_at, responsible_employee_id)
select v.full_name, v.phone, v.email, v.comment, v.registered_at::timestamp, (select employee_id from employee where full_name = v.employee_name)
from (values
    ('Екатерина Зайцева', '+79220000001', 'zaitseva@example.test', 'Ищет двухкомнатную квартиру', '2026-09-02 10:00', 'Иван Петров'),
    ('Артем Васильев', '+79220000002', null, 'Предпочитает центр', '2026-09-05 11:00', 'Мария Волкова'),
    ('Светлана Котова', '+79220000003', 'kotova@example.test', null, '2026-09-09 09:30', 'Иван Петров'),
    ('Михаил Попов', '+79220000004', null, 'Покупка для семьи', '2026-09-12 12:00', 'Дмитрий Орлов'),
    ('Юлия Сергеева', '+79220000005', 'sergeeva@example.test', null, '2026-09-15 13:00', 'Мария Волкова'),
    ('Андрей Макаров', '+79220000006', null, null, '2026-09-20 14:00', 'Иван Петров'),
    ('Виктория Романова', '+79220000007', 'romanova@example.test', 'Ограничен бюджет', '2026-10-01 10:00', 'Дмитрий Орлов'),
    ('Николай Егоров', '+79220000008', null, null, '2026-10-04 16:00', 'Мария Волкова'),
    ('Дарья Фролова', '+79220000009', null, 'Готова рассмотреть студию', '2026-10-10 11:30', 'Иван Петров'),
    ('Олег Титов', '+79220000010', 'titov@example.test', null, '2026-10-15 12:30', 'Дмитрий Орлов')
) as v(full_name, phone, email, comment, registered_at, employee_name);

-- 3. Объекты недвижимости 
insert into property (address, district, area, room_count, floor, price, status, registered_at, owner_id, responsible_employee_id)
select v.address, v.district, v.area, v.room_count, v.floor, v.price, v.status, v.registered_at::timestamp, (select owner_id from owner where full_name = v.owner_name), (select employee_id from employee where full_name = v.employee_name)
from (values
    ('ул. Ленина, д. 12', 'Центральный', 48, 2, 4, 7800000, 'available', '2026-09-03', 'Ольга Морозова', 'Иван Петров'),
    ('пр-т Мира, д. 40', 'Центральный', 72, 3, 7, 12900000, 'reserved', '2026-09-05', 'Алексей Кузнецов', 'Мария Волкова'),
    ('ул. Взлетная, д. 18', 'Советский', 35, 1, 9, 5400000, 'available', '2026-09-08', 'Наталья Белова', 'Иван Петров'),
    ('ул. 9 Мая, д. 61', 'Советский', 58, 2, 5, 8300000, 'sold', '2026-09-09', 'Сергей Федоров', 'Дмитрий Орлов'),
    ('ул. Судостроительная, д. 22', 'Свердловский', 44, 2, 3, 6000000, 'available', '2026-09-11', 'Ирина Павлова', 'Мария Волкова'),
    ('ул. Красной Армии, д. 15', 'Центральный', 89, 3, 6, 15600000, 'available', '2026-09-14', 'Павел Никитин', 'Мария Волкова'),
    ('ул. Калинина, д. 30', 'Железнодорожный', 31, 1, 2, 4800000, 'reserved', '2026-09-17', 'Татьяна Громова', 'Дмитрий Орлов'),
    ('ул. Матросова, д. 9', 'Свердловский', 64, 3, 8, 9200000, 'available', '2026-09-19', 'Андрей Лебедев', 'Мария Волкова'),
    ('ул. Шахтеров, д. 55', 'Советский', 52, 2, 10, 8100000, 'sold', '2026-09-22', 'Ольга Морозова', 'Иван Петров'),
    ('ул. Копылова, д. 7', 'Железнодорожный', 41, 1, 4, 6200000, 'available', '2026-09-25', 'Наталья Белова', 'Дмитрий Орлов'),
    ('ул. Парусная, д. 14', 'Свердловский', 77, 3, 11, 11900000, 'available', '2026-10-02', 'Ирина Павлова', 'Мария Волкова'),
    ('ул. Алексеева, д. 49', 'Советский', 60, 2, 12, 9500000, 'reserved', '2026-10-07', 'Павел Никитин', 'Иван Петров')
) as v(address, district, area, room_count, floor, price, status, registered_at, owner_name, employee_name);

-- 4. Требования клиентов
insert into client_requirement (district, price_from, price_to, area_from, area_to, room_count, client_id)
select v.district, v.price_from, v.price_to, v.area_from, v.area_to, v.room_count, (select client_id from client where full_name = v.client_name)
from (values
    ('Екатерина Зайцева', 'Советский', 5000000, 9000000, 40, 65, 2),
    ('Артем Васильев', 'Центральный', 7000000, 16000000, 50, 100, null),
    ('Светлана Котова', null, 4500000, 6500000, 30, 50, 1),
    ('Михаил Попов', 'Свердловский', 6000000, 12000000, 55, 90, 3),
    ('Юлия Сергеева', 'Центральный', 10000000, 17000000, 65, null, 3),
    ('Виктория Романова', null, 4000000, 6000000, null, 45, 1),
    ('Николай Егоров', 'Железнодорожный', 4500000, 7500000, 30, 55, null),
    ('Дарья Фролова', null, null, 6500000, 25, 50, 1)
) as v(client_name, district, price_from, price_to, area_from, area_to, room_count);

-- 5. Просмотры
insert into viewing (scheduled_at, status, result, client_decision, comment, client_id, property_id, employee_id)
select v.scheduled_at::timestamp, v.status, v.result, v.client_decision, v.comment, (select client_id from client where full_name = v.client_name), (select property_id from property where address = v.address), (select employee_id from employee where full_name = v.employee_name)
from (values
    ('Екатерина Зайцева', 'ул. Ленина, д. 12', 'Иван Петров', '2026-10-20 11:00', 'completed', 'Осмотрен', 'Думает', null),
    ('Артем Васильев', 'пр-т Мира, д. 40', 'Мария Волкова', '2026-10-20 12:00', 'completed', 'Осмотрен', 'Заинтересован', null),
    ('Светлана Котова', 'ул. Взлетная, д. 18', 'Иван Петров', '2026-10-21 13:00', 'completed', 'Осмотрен', 'Отказ', 'Не устроен этаж'),
    ('Михаил Попов', 'ул. 9 Мая, д. 61', 'Дмитрий Орлов', '2026-10-22 14:00', 'completed', 'Осмотрен', 'Заинтересован', null),
    ('Юлия Сергеева', 'ул. Красной Армии, д. 15', 'Мария Волкова', '2026-10-23 12:00', 'completed', 'Осмотрен', 'Думает', null),
    ('Андрей Макаров', 'ул. Шахтеров, д. 55', 'Иван Петров', '2026-10-24 11:00', 'completed', 'Осмотрен', 'Заинтересован', null),
    ('Виктория Романова', 'ул. Калинина, д. 30', 'Дмитрий Орлов', '2026-12-01 10:00', 'scheduled', null, null, null),
    ('Николай Егоров', 'ул. Парусная, д. 14', 'Мария Волкова', '2026-12-02 11:00', 'scheduled', null, null, null),
    ('Дарья Фролова', 'ул. Ленина, д. 12', 'Иван Петров', '2026-12-03 12:00', 'scheduled', null, null, null),
    ('Олег Титов', 'ул. Копылова, д. 7', 'Дмитрий Орлов', '2026-11-20 13:00', 'cancelled', null, null, 'Клиент отменил')
) as v(client_name, address, employee_name, scheduled_at, status, result, client_decision, comment);

-- 6. Сделки
insert into deal (opened_at, stage, closed_at, final_price, result, client_id, property_id, employee_id)
select v.opened_at::timestamp, v.stage, v.closed_at::timestamp, v.final_price, v.result, (select client_id from client where full_name = v.client_name), (select property_id from property where address = v.address), (select employee_id from employee where full_name = v.employee_name)
from (values
    ('Михаил Попов', 'ул. 9 Мая, д. 61', 'Дмитрий Орлов', '2026-10-22 16:00', 'closed', '2026-10-30 15:00', 8100000, 'successful'),
    ('Андрей Макаров', 'ул. Шахтеров, д. 55', 'Иван Петров', '2026-10-24 14:00', 'closed', '2026-11-05 15:00', 7900000, 'successful'),
    ('Артем Васильев', 'пр-т Мира, д. 40', 'Мария Волкова', '2026-10-20 15:00', 'negotiation', null, null, null),
    ('Виктория Романова', 'ул. Калинина, д. 30', 'Дмитрий Орлов', '2026-11-01 12:00', 'documents', null, null, null),
    ('Юлия Сергеева', 'ул. Красной Армии, д. 15', 'Мария Волкова', '2026-10-23 15:00', 'cancelled', '2026-10-28 12:00', null, 'cancelled'),
    ('Екатерина Зайцева', 'ул. Алексеева, д. 49', 'Иван Петров', '2026-11-04 10:00', 'negotiation', null, null, null)
) as v(client_name, address, employee_name, opened_at, stage, closed_at, final_price, result);

-- 7. История изменений
insert into history_record (author_employee_id, property_id, client_id, deal_id, changed_at, field_name, change_type, old_value, new_value)
values
    ((select employee_id from employee where full_name = 'Анна Соколова'), (select property_id from property where address = 'ул. 9 Мая, д. 61'), null, null, '2026-10-30 16:00', 'status', 'update', 'available', 'sold'),
    ((select employee_id from employee where full_name = 'Иван Петров'), (select property_id from property where address = 'ул. Шахтеров, д. 55'), null, null, '2026-11-05 16:00', 'status', 'update', 'reserved', 'sold'),
    ((select employee_id from employee where full_name = 'Мария Волкова'), (select property_id from property where address = 'пр-т Мира, д. 40'), null, null, '2026-10-21 09:00', 'status', 'update', 'available', 'reserved'),
    ((select employee_id from employee where full_name = 'Дмитрий Орлов'), null, (select client_id from client where full_name = 'Виктория Романова'), null, '2026-11-01 11:00', 'comment', 'update', 'Не указан', 'Ограничен бюджет'),
    ((select employee_id from employee where full_name = 'Анна Соколова'), null, null, (select d.deal_id from deal d join client c on c.client_id = d.client_id join property p on p.property_id = d.property_id where c.full_name = 'Михаил Попов' and p.address = 'ул. 9 Мая, д. 61'), '2026-10-30 15:30', 'stage', 'update', 'documents', 'closed');

commit;
