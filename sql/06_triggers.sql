-- журналирование изменений недвижимости

create or replace function log_property_changes()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_author_id integer;
begin
    -- если значимые поля не менялись, историю не создаем
    if old.price is not distinct from new.price
       and old.status is not distinct from new.status
       and old.responsible_employee_id is not distinct from new.responsible_employee_id then
        return new;
    end if;

    -- определяем сотрудника по учетной записи
    select employee_id
    into v_author_id
    from public.employee_db_user
    where db_username = session_user;

    if v_author_id is null then
        raise exception 'Учетная запись не связана с сотрудником';
    end if;

    -- изменение цены
    if old.price is distinct from new.price then
        insert into public.history_record (
            author_employee_id, property_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.property_id,
            current_timestamp, 'price', 'update',
            old.price::text, new.price::text
        );
    end if;

    -- изменение статуса
    if old.status is distinct from new.status then
        insert into public.history_record (
            author_employee_id, property_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.property_id,
            current_timestamp, 'status', 'update',
            old.status, new.status
        );
    end if;

    -- изменение ответственного сотрудника
    if old.responsible_employee_id is distinct from new.responsible_employee_id then
        insert into public.history_record (
            author_employee_id, property_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.property_id,
            current_timestamp, 'responsible_employee_id', 'update',
            old.responsible_employee_id::text,
            new.responsible_employee_id::text
        );
    end if;

    return new;
end;
$$;

create or replace trigger trg_property_history
after update of price, status, responsible_employee_id
on property
for each row
execute function log_property_changes();

-- журналирование изменений сделок

create or replace function log_deal_changes()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_author_id integer;
begin
    -- проверяем, были ли изменения
    if old.stage is not distinct from new.stage
       and old.final_price is not distinct from new.final_price
       and old.result is not distinct from new.result
       and old.employee_id is not distinct from new.employee_id then
        return new;
    end if;

    -- получаем сотрудника, выполнившего изменение
    select employee_id
	into v_author_id
	from public.employee_db_user
	where db_username = session_user;

	if v_author_id is null then
    raise exception 'Учетная запись не связана с сотрудником';
	end if;

    -- история изменения этапа сделки
    if old.stage is distinct from new.stage then
        insert into public.history_record (
            author_employee_id, deal_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.deal_id,
            current_timestamp, 'stage', 'update',
            old.stage, new.stage
        );
    end if;

    -- история изменения итоговой стоимости
    if old.final_price is distinct from new.final_price then
        insert into public.history_record (
            author_employee_id, deal_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.deal_id,
            current_timestamp, 'final_price', 'update',
            old.final_price::text, new.final_price::text
        );
    end if;

    -- история изменения результата сделки
    if old.result is distinct from new.result then
        insert into public.history_record (
            author_employee_id, deal_id,
            changed_at, field_name, change_type,
            old_value, new_value
        )
        values (
            v_author_id, new.deal_id,
            current_timestamp, 'result', 'update',
            old.result, new.result
        );
    end if;

    if old.employee_id is distinct from new.employee_id then
        insert into public.history_record (
            author_employee_id, deal_id, changed_at,
            field_name, change_type, old_value, new_value
        ) values (
            v_author_id, new.deal_id, current_timestamp,
            'employee_id', 'update',
            old.employee_id::text, new.employee_id::text
        );
    end if;

    return new;
end;
$$;

create or replace trigger trg_deal_history
after update of stage, final_price, result, employee_id
on deal
for each row
execute function log_deal_changes();

-- проверка статуса недвижимости

create or replace function check_property_status()
returns trigger
language plpgsql
as $$
begin
    -- если статус не изменился, проверка не нужна
    if old.status is not distinct from new.status then
        return new;
    end if;

    -- доступный объект можно зарезервировать
    if old.status = 'available'
       and new.status = 'reserved' then
        return new;
    end if;

    -- зарезервированный объект можно продать
    if old.status = 'reserved'
       and new.status = 'sold' then
        return new;
    end if;

    -- при отмене сделки резервирование можно снять
    if old.status = 'reserved'
       and new.status = 'available' then
        return new;
    end if;

    -- все остальные переходы запрещены
    raise exception
        'Недопустимое изменение статуса объекта: % -> %',
        old.status, new.status;
end;
$$;

create or replace trigger trg_property_status
before update of status
on property
for each row
execute function check_property_status();

-- проверка этапа сделки

create or replace function check_deal_stage()
returns trigger
language plpgsql
as $$
begin
    -- если этап не изменился, пропускаем проверку
    if old.stage is not distinct from new.stage then
        return new;
    end if;

    -- переход от переговоров к оформлению документов
    if old.stage = 'negotiation'
       and new.stage = 'documents' then
        return new;
    end if;

    -- отмена сделки на этапе переговоров или документов
    if old.stage in ('negotiation', 'documents')
       and new.stage = 'cancelled' then
        return new;
    end if;

    -- успешное завершение сделки
    if old.stage = 'documents'
       and new.stage = 'closed' then

        if new.result is distinct from 'successful'
           or new.final_price is null
           or new.final_price <= 0
           or new.closed_at is null then
            raise exception
                'Для завершения сделки необходимы результат, итоговая цена и дата';
        end if;

        return new;
    end if;

    -- остальные переходы запрещены
    raise exception
        'Недопустимый переход этапа сделки: % -> %',
        old.stage, new.stage;
end;
$$;

create or replace trigger trg_deal_stage
before update of stage
on deal
for each row
execute function check_deal_stage();

-- журналирование переназначения клиента
create or replace function public.log_client_responsible_changes()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_author_id integer;
begin
    if old.responsible_employee_id is not distinct from new.responsible_employee_id then
        return new;
    end if;

    select employee_id into v_author_id
    from public.employee_db_user
    where db_username = session_user;

    if v_author_id is null then
        raise exception 'Учетная запись не связана с сотрудником';
    end if;

    insert into public.history_record (
        author_employee_id, client_id, changed_at,
        field_name, change_type, old_value, new_value
    ) values (
        v_author_id, new.client_id, current_timestamp,
        'responsible_employee_id', 'update',
        old.responsible_employee_id::text, new.responsible_employee_id::text
    );

    return new;
end;
$$;

create or replace trigger trg_client_responsible_history
after update of responsible_employee_id
on public.client
for each row
execute function public.log_client_responsible_changes();
