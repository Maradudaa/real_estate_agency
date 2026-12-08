import re
import tkinter as tk
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, simpledialog, ttk

import psycopg

from database import connect_db


# 1. Справочники перевода: в БД хранятся английские коды, пользователь видит русский

PROPERTY_STATUS = {
    "available": "Доступен",
    "reserved": "Зарезервирован",
    "sold": "Продан",
}
VIEWING_STATUS = {
    "scheduled": "Назначен",
    "completed": "Проведён",
    "cancelled": "Отменён",
}
DEAL_STAGE = {
    "negotiation": "Переговоры",
    "documents": "Оформление документов",
    "closed": "Завершена",
    "cancelled": "Отменена",
}
DEAL_RESULT = {
    "successful": "Успешно",
    "cancelled": "Отменена",
}
HISTORY_FIELD = {
    "price": "Цена",
    "status": "Статус объекта",
    "stage": "Этап сделки",
    "final_price": "Итоговая цена",
    "result": "Результат сделки",
    "responsible_employee_id": "Ответственный",
    "employee_id": "Ответственный",
    "comment": "Комментарий",
}
HISTORY_CHANGE = {"update": "Изменение", "insert": "Создание", "delete": "Удаление"}
ROLE_TITLE = {"realtor": "Риелтор", "manager": "Руководитель"}

ALL_STATUSES = "Все статусы"
ALL_DISTRICTS = "Все районы"
EMPTY = "—"

# Понятные тексты для нарушений ограничений БД
CONSTRAINT_MESSAGES = {
    "uq_viewing_property_time": "На это время для объекта уже назначен показ",
    "uq_viewing_employee_time": "У вас уже назначен показ на это время",
    "uq_deal_successful_property": "Этот объект уже продан",
    "ck_property_price": "Цена объекта должна быть положительной",
    "ck_property_area": "Площадь должна быть положительной",
    "ck_property_rooms": "Количество комнат должно быть положительным",
    "ck_requirement_price": "Некорректный диапазон цен в требованиях",
    "ck_requirement_area": "Некорректный диапазон площади в требованиях",
    "ck_requirement_rooms": "Количество комнат должно быть положительным",
    "ck_deal_price": "Итоговая цена должна быть положительной",
}


def label_of(mapping, key):
    """Русская подпись для кода из БД."""
    if key is None:
        return EMPTY
    return mapping.get(key, key)


def key_of(mapping, label):
    """Обратное преобразование: русская подпись -> код (или None)."""
    for key, value in mapping.items():
        if value == label:
            return key
    return None



# 2. Слой работы с БД

class LoginError(Exception):
    """Ошибка входа с понятным пользователю текстом."""


class Aborted(Exception):
    """Пользователь отказался в диалоге подтверждения - форму не закрываем."""


class Session:
    """Текущее подключение и сотрудник. Роль берётся из таблицы employee -
    того же источника, который проверяют хранимые процедуры."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.connection = None
        self.employee_id = None
        self.full_name = None
        self.role = None

    @property
    def is_realtor(self):
        return self.role == "realtor"

    @property
    def is_manager(self):
        return self.role == "manager"

    @property
    def role_title(self):
        return ROLE_TITLE.get(self.role, "")

    def open(self, username, password):
        connection = connect_db(username, password)
        try:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute("""
                    select e.employee_id, e.full_name, e.role, e.is_active
                    from public.employee e
                    where e.employee_id = public.current_employee_id()
                """)
                row = cursor.fetchone()

            if row is None:
                raise LoginError(
                    "Учётная запись базы данных не связана с сотрудником агентства."
                )
            employee_id, full_name, role, is_active = row
            if not is_active:
                raise LoginError("Сотрудник деактивирован, вход запрещён.")
            if role not in ROLE_TITLE:
                raise LoginError("У сотрудника не назначена роль в системе.")
        except Exception:
            connection.close()
            raise

        self.connection = connection
        self.employee_id = employee_id
        self.full_name = full_name
        self.role = role

    def close(self):
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
        self.reset()


session = Session()
APP = None 


def query(sql, params=None):
    """Чтение данных (подключение в autocommit, права и RLS проверяет БД)."""
    with session.connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def run_in_transaction(work):
    """Выполнить work(cursor) атомарно: при любой ошибке откат (NFR-04)."""
    with session.connection.transaction():
        with session.connection.cursor() as cursor:
            return work(cursor)


def call_procedure(name, *args):
    """call public.<name>(...) - единственный путь изменения сделок и показов."""
    placeholders = ", ".join(["%s"] * len(args))
    run_in_transaction(
        lambda cursor: cursor.execute(f"call public.{name}({placeholders})", args)
    )


def error_text(error):
    """Читаесое сообщение вместо технического трейса PostgreSQL."""
    if isinstance(error, (ValueError, LoginError)):
        return str(error)

    diag = getattr(error, "diag", None)
    constraint = getattr(diag, "constraint_name", None) if diag else None
    if constraint in CONSTRAINT_MESSAGES:
        return CONSTRAINT_MESSAGES[constraint]

    if isinstance(error, psycopg.errors.InsufficientPrivilege):
        return "Недостаточно прав для операции, либо запись вам недоступна."
    if isinstance(error, psycopg.errors.RaiseException) and diag and diag.message_primary:
        return diag.message_primary  # сообщения наших процедур и триггеров
    if isinstance(error, psycopg.errors.NumericValueOutOfRange):
        return "Числовое значение слишком большое."
    if isinstance(error, (psycopg.OperationalError, psycopg.InterfaceError)):
        return "Потеряно соединение с базой данных. Войдите в систему заново."
    if isinstance(error, psycopg.Error) and diag and diag.message_primary:
        return diag.message_primary
    return str(error)


def connection_lost(error):
    if not isinstance(error, (psycopg.OperationalError, psycopg.InterfaceError)):
        return False
    connection = session.connection
    return connection is None or connection.closed or connection.broken


def report_error(title, error, parent=None):
    messagebox.showerror(title, error_text(error), parent=parent)
    if connection_lost(error) and APP is not None:
        APP.logout()


# загрузчики справочников для выпадающих списков 

def load_client_options():
    rows = query("select client_id, full_name from public.client order by full_name, client_id")
    return {f"{name} (ID: {cid})": cid for cid, name in rows}


def load_property_options(only_available=False):
    sql = "select property_id, address from public.property"
    if only_available:
        sql += " where status = 'available'"
    sql += " order by address, property_id"
    return {f"{address} (ID: {pid})": pid for pid, address in query(sql)}


def load_owner_options():
    rows = query("select owner_id, full_name from public.owner order by full_name, owner_id")
    return {f"{name} (ID: {oid})": oid for oid, name in rows}


def load_district_names():
    rows = query("""
        select distinct district from public.property
        where district is not null order by district
    """)
    return [row[0] for row in rows]


# 3. Форматирование и проверка ввода

def format_price(value):
    if value is None:
        return EMPTY
    return f"{Decimal(value):,.2f}".replace(",", " ")


def format_dt(value, with_seconds=False):
    if value is None:
        return EMPTY
    return value.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")


def text_or_dash(value):
    return EMPTY if value is None or value == "" else str(value)


def parse_decimal(text, name, places=2, allow_empty=False, limit=Decimal(10) ** 13):
    cleaned = text.strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    if not cleaned:
        if allow_empty:
            return None
        raise ValueError(f"Заполните поле «{name}».")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError(f"Поле «{name}» должно быть числом.") from None
    if not value.is_finite() or value <= 0:
        raise ValueError(f"Поле «{name}» должно быть положительным числом.")
    if value.as_tuple().exponent < -places:
        raise ValueError(f"В поле «{name}» не более {places} знаков после запятой.")
    if value >= limit:
        raise ValueError(f"Значение в поле «{name}» слишком большое.")
    return value


def parse_int(text, name, allow_empty=False, minimum=1, maximum=10000):
    cleaned = text.strip()
    if not cleaned:
        if allow_empty:
            return None
        raise ValueError(f"Заполните поле «{name}».")
    try:
        value = int(cleaned)
    except ValueError:
        raise ValueError(f"Поле «{name}» должно быть целым числом.") from None
    if value < minimum or value > maximum:
        raise ValueError(f"Поле «{name}» должно быть от {minimum} до {maximum}.")
    return value


def parse_datetime(text):
    cleaned = text.strip()
    for pattern in ("%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M"):
        try:
            return datetime.strptime(cleaned, pattern)
        except ValueError:
            continue
    raise ValueError("Введите дату и время в формате ГГГГ-ММ-ДД ЧЧ:ММ.")


def parse_date(text, name):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"Поле «{name}»: укажите дату в формате ГГГГ-ММ-ДД.") from None


def require_text(text, name, max_length=None):
    value = text.strip()
    if not value:
        raise ValueError(f"Заполните поле «{name}».")
    if max_length and len(value) > max_length:
        raise ValueError(f"Поле «{name}»: не более {max_length} символов.")
    return value


def check_phone(text):
    phone = require_text(text, "Телефон", 30)
    if not re.fullmatch(r"\+?[0-9][0-9\s()\-]{5,28}", phone):
        raise ValueError("Телефон указан некорректно (пример: +79001234567).")
    return phone


def check_email(text):
    email = text.strip()
    if not email:
        return None
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email указан некорректно.")
    return email

# 4. Переиспользуемые виджеты
class TableWindow(tk.Toplevel):


    def __init__(self, parent, title, columns, loader, to_row,
                 geometry="1100x560", status_filter=None):
        super().__init__(parent)
        self.title(title)
        self.geometry(geometry)
        self.transient(parent)

        self.loader = loader
        self.to_row = to_row
        self.status_filter = status_filter  
        self.all_records = []
        self.records = {}

        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=title, font=("Arial", 16, "bold")).pack(anchor="w", pady=(0, 10))

        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Поиск:").pack(side="left")
        self.search_var = tk.StringVar()
        ttk.Entry(bar, textvariable=self.search_var, width=32).pack(side="left", padx=(6, 14))
        self.search_var.trace_add("write", lambda *_: self.apply_filter())

        self.status_var = tk.StringVar(value=ALL_STATUSES)
        if status_filter:
            ttk.Label(bar, text="Статус:").pack(side="left")
            combo = ttk.Combobox(
                bar, state="readonly", width=26, textvariable=self.status_var,
                values=[ALL_STATUSES] + list(status_filter[1].values()),
            )
            combo.pack(side="left", padx=(6, 14))
            combo.bind("<<ComboboxSelected>>", lambda event: self.apply_filter())
        ttk.Button(bar, text="Сбросить", command=self.reset_filters).pack(side="left")

        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        grid.rowconfigure(0, weight=1)
        grid.columnconfigure(0, weight=1)

        keys = [key for key, _, _ in columns]
        self.tree = ttk.Treeview(grid, columns=keys, show="headings")
        for key, heading, width in columns:
            self.tree.heading(key, text=heading)
            self.tree.column(key, width=width, minwidth=50)
        scroll_y = ttk.Scrollbar(grid, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(grid, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        self.count_label = ttk.Label(body, text="")
        self.count_label.pack(anchor="w", pady=(8, 4))

        self.buttons = ttk.Frame(body)
        self.buttons.pack(fill="x")
        ttk.Button(self.buttons, text="Обновить", command=self.reload).pack(side="left")
        ttk.Button(self.buttons, text="Закрыть", command=self.destroy).pack(side="right")

        self.reload()

    def add_button(self, text, command):
        ttk.Button(self.buttons, text=text, command=command).pack(side="left", padx=(10, 0))

    def reset_filters(self):
        self.search_var.set("")
        self.status_var.set(ALL_STATUSES)
        self.apply_filter()

    def reload(self):
        try:
            self.all_records = self.loader()
        except Exception as error:
            report_error("Не удалось загрузить данные", error, self)
            return
        self.apply_filter()

    def apply_filter(self):
        needle = self.search_var.get().strip().lower()
        status_key = None
        if self.status_filter:
            status_key = key_of(self.status_filter[1], self.status_var.get())

        self.tree.delete(*self.tree.get_children())
        self.records = {}
        for record in self.all_records:
            if status_key is not None and record[self.status_filter[0]] != status_key:
                continue
            row = self.to_row(record)
            if needle and needle not in " ".join(str(value) for value in row).lower():
                continue
            iid = str(len(self.records))
            self.records[iid] = record
            self.tree.insert("", "end", iid=iid, values=row)

        self.count_label.config(
            text=f"Показано записей: {len(self.records)} из {len(self.all_records)}"
        )

    def selected(self, message="Выберите запись в таблице."):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Ничего не выбрано", message, parent=self)
            return None
        return self.records[selection[0]]


class FormDialog(tk.Toplevel):
    

    def __init__(self, parent, title, fields, submit, initial=None,
                 submit_text="Сохранить", on_done=None, geometry=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.submit = submit
        self.on_done = on_done
        self.fields = fields
        self.widgets = {}
        self.choices = {}
        initial = initial or {}

        self.body = ttk.Frame(self, padding=20)
        self.body.pack(fill="both", expand=True)
        ttk.Label(self.body, text=title, font=("Arial", 14, "bold")).pack(anchor="w", pady=(0, 12))

        for key, caption, kind in fields:
            if kind == "check":
                var = tk.BooleanVar(value=bool(initial.get(key, False)))
                ttk.Checkbutton(self.body, text=caption, variable=var).pack(anchor="w", pady=(4, 10))
                self.widgets[key] = var
                continue

            ttk.Label(self.body, text=caption).pack(anchor="w")
            if kind == "choice":
                widget = ttk.Combobox(self.body, state="readonly")
                self.choices[key] = {}
            elif kind == "combo":
                widget = ttk.Combobox(self.body)
            else:
                widget = ttk.Entry(self.body)
            value = initial.get(key)
            if value is not None and kind != "choice":
                widget.insert(0, str(value))
            widget.pack(fill="x", pady=(3, 10))
            self.widgets[key] = widget

        self.footer = ttk.Frame(self.body)
        self.footer.pack(fill="x", pady=(8, 0))
        ttk.Button(self.footer, text=submit_text, command=self._submit).pack(side="left")
        ttk.Button(self.footer, text="Отмена", command=self.destroy).pack(side="right")

        if geometry:
            self.geometry(geometry)
        self.bind("<Return>", lambda event: self._submit())
        self.bind("<Escape>", lambda event: self.destroy())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def add_footer_button(self, text, command):
        ttk.Button(self.footer, text=text, command=command).pack(side="left", padx=(10, 0))

    def set_choices(self, key, options, select=None, locked=False):
        self.choices[key] = options
        widget = self.widgets[key]
        widget["values"] = list(options)
        widget.set("")
        if select is not None:
            for caption, value in options.items():
                if value == select:
                    widget.set(caption)
                    break
        if locked:
            widget.configure(state="disabled")

    def set_suggestions(self, key, values):
        self.widgets[key]["values"] = list(values)

    def values(self):
        result = {}
        for key, _, kind in self.fields:
            widget = self.widgets[key]
            if kind == "check":
                result[key] = widget.get()
            elif kind == "choice":
                result[key] = self.choices[key].get(widget.get())
            else:
                result[key] = widget.get().strip()
        return result

    def _submit(self):
        try:
            message = self.submit(self.values())
        except Aborted:
            return
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self)
            return
        except Exception as error:
            report_error("Ошибка сохранения", error, self)
            return

        parent = self.master
        self.destroy()
        if self.on_done:
            self.on_done()
        if message:
            messagebox.showinfo("Готово", message, parent=parent)



# 5. Окна функций

def open_owner_form(parent, on_saved=None):
    def submit(v):
        full_name = require_text(v["full_name"], "ФИО", 200)
        phone = check_phone(v["phone"])
        email = check_email(v["email"])

        def work(cursor):
            cursor.execute("""
                insert into public.owner (full_name, phone, email, is_representative)
                values (%s, %s, %s, %s) returning owner_id
            """, (full_name, phone, email, v["is_representative"]))
            return cursor.fetchone()[0]

        owner_id = run_in_transaction(work)
        if on_saved:
            on_saved(owner_id)
        return "Собственник зарегистрирован."

    FormDialog(
        parent, "Новый собственник",
        [("full_name", "ФИО", "text"), ("phone", "Телефон", "text"),
         ("email", "Email", "text"), ("is_representative", "Представитель собственника", "check")],
        submit, geometry="430x400",
    )


def open_add_property(app):
    try:
        owners = load_owner_options()
        districts = load_district_names()
    except Exception as error:
        report_error("Не удалось загрузить данные", error, app.root)
        return

    def submit(v):
        if v["owner"] is None:
            raise ValueError("Выберите собственника.")
        address = require_text(v["address"], "Адрес", 300)
        district = require_text(v["district"], "Район", 120)
        area = parse_decimal(v["area"], "Площадь, м²", limit=Decimal(10) ** 8)
        rooms = parse_int(v["room_count"], "Количество комнат", maximum=100)
        floor = parse_int(v["floor"], "Этаж", allow_empty=True, minimum=-5, maximum=200)
        price = parse_decimal(v["price"], "Стоимость, руб.")

        def work(cursor):
            cursor.execute("""
                insert into public.property (
                    owner_id, responsible_employee_id, address, district,
                    area, room_count, floor, price, status
                )
                values (%s, public.current_employee_id(), %s, %s, %s, %s, %s, %s, 'available')
                returning property_id
            """, (v["owner"], address, district, area, rooms, floor, price))
            return cursor.fetchone()[0]

        return f"Объект №{run_in_transaction(work)} добавлен."

    def new_owner_saved(owner_id):
        dialog.set_choices("owner", load_owner_options(), select=owner_id)

    dialog = FormDialog(
        app.root, "Добавление недвижимости",
        [("owner", "Собственник", "choice"), ("address", "Адрес", "text"),
         ("district", "Район", "combo"), ("area", "Площадь, м²", "text"),
         ("room_count", "Количество комнат", "text"), ("floor", "Этаж", "text"),
         ("price", "Стоимость, руб.", "text")],
        submit, submit_text="Добавить объект", geometry="500x640",
        on_done=lambda: (app.reload_districts(), app.refresh_catalog()),
    )
    dialog.set_choices("owner", owners)
    dialog.set_suggestions("district", districts)
    dialog.add_footer_button(
        "+ Новый собственник", lambda: open_owner_form(dialog, new_owner_saved)
    )


def edit_property_price(app):
    record = app.selected_property()
    if record is None:
        return
    property_id, price, status = record[0], record[5], record[6]
    if status == "sold":
        messagebox.showwarning(
            "Недоступно", "Нельзя менять цену проданного объекта.", parent=app.root
        )
        return

    text = simpledialog.askstring(
        "Изменение стоимости",
        f"Объект №{property_id}\nВведите новую стоимость, руб.:",
        initialvalue=str(price), parent=app.root,
    )
    if text is None:
        return
    try:
        new_price = parse_decimal(text, "Стоимость")

        def work(cursor):
            cursor.execute("""
                update public.property set price = %s
                where property_id = %s returning property_id
            """, (new_price, property_id))
            if cursor.fetchone() is None:
                raise ValueError("Объект недоступен для изменения.")

        run_in_transaction(work)
    except ValueError as error:
        messagebox.showwarning("Проверьте данные", str(error), parent=app.root)
        return
    except Exception as error:
        report_error("Ошибка изменения стоимости", error, app.root)
        return

    messagebox.showinfo("Готово", "Стоимость обновлена, изменение записано в историю.", parent=app.root)
    app.refresh_catalog()


# клиенты

def open_clients(app):
    def loader():
        return query("""
            select c.client_id, c.full_name, c.phone, c.email, c.comment,
                   coalesce(e.full_name, 'Сотрудник №' || c.responsible_employee_id)
            from public.client c
            left join public.employee e on e.employee_id = c.responsible_employee_id
            order by c.client_id
        """)

    def to_row(r):
        return (r[0], r[1], r[2], text_or_dash(r[3]), text_or_dash(r[4]), r[5])

    window = TableWindow(
        app.root, "Клиенты",
        [("id", "ID", 60), ("name", "ФИО", 200), ("phone", "Телефон", 140),
         ("email", "Email", 190), ("comment", "Комментарий", 260), ("realtor", "Ответственный", 180)],
        loader, to_row, geometry="1100x560",
    )

    def client_form(record=None):
        def submit(v):
            full_name = require_text(v["full_name"], "ФИО", 200)
            phone = check_phone(v["phone"])
            email = check_email(v["email"])
            comment = v["comment"] or None

            def work(cursor):
                if record:
                    cursor.execute("""
                        update public.client
                        set full_name = %s, phone = %s, email = %s, comment = %s
                        where client_id = %s returning client_id
                    """, (full_name, phone, email, comment, record[0]))
                else:
                    cursor.execute("""
                        insert into public.client
                            (responsible_employee_id, full_name, phone, email, comment)
                        values (public.current_employee_id(), %s, %s, %s, %s)
                        returning client_id
                    """, (full_name, phone, email, comment))
                if cursor.fetchone() is None:
                    raise ValueError("Клиент недоступен для изменения.")

            run_in_transaction(work)
            return "Данные клиента сохранены."

        initial = {}
        if record:
            initial = {"full_name": record[1], "phone": record[2],
                       "email": record[3], "comment": record[4]}
        FormDialog(
            window, "Редактирование клиента" if record else "Новый клиент",
            [("full_name", "ФИО", "text"), ("phone", "Телефон", "text"),
             ("email", "Email", "text"), ("comment", "Комментарий", "text")],
            submit, initial=initial, geometry="460x420",
            on_done=lambda: (window.reload(), app.reload_clients()),
        )

    if session.is_realtor:
        window.add_button("Добавить клиента", lambda: client_form())

        def edit():
            record = window.selected("Выберите клиента.")
            if record:
                client_form(record)

        window.add_button("Редактировать", edit)


#  требования клиентов 

def open_requirements(app):
    def loader():
        return query("""
            select r.requirement_id, r.client_id, c.full_name, r.district,
                   r.price_from, r.price_to, r.area_from, r.area_to, r.room_count
            from public.client_requirement r
            join public.client c on c.client_id = r.client_id
            order by r.requirement_id
        """)

    def to_row(r):
        return (r[0], f"{r[2]} (ID: {r[1]})", text_or_dash(r[3]),
                format_price(r[4]), format_price(r[5]),
                text_or_dash(r[6]), text_or_dash(r[7]), text_or_dash(r[8]))

    window = TableWindow(
        app.root, "Требования клиентов",
        [("id", "ID", 55), ("client", "Клиент", 230), ("district", "Район", 130),
         ("pf", "Цена от", 120), ("pt", "Цена до", 120), ("af", "Площадь от", 100),
         ("at", "Площадь до", 100), ("rooms", "Комнат", 80)],
        loader, to_row, geometry="1100x560",
    )

    def form(record=None):
        try:
            clients = load_client_options()
            districts = load_district_names()
        except Exception as error:
            report_error("Не удалось загрузить данные", error, window)
            return

        def submit(v):
            client_id = record[1] if record else v["client"]
            if client_id is None:
                raise ValueError("Выберите клиента.")
            price_from = parse_decimal(v["price_from"], "Цена от", allow_empty=True)
            price_to = parse_decimal(v["price_to"], "Цена до", allow_empty=True)
            area_from = parse_decimal(v["area_from"], "Площадь от", allow_empty=True, limit=Decimal(10) ** 8)
            area_to = parse_decimal(v["area_to"], "Площадь до", allow_empty=True, limit=Decimal(10) ** 8)
            rooms = parse_int(v["room_count"], "Количество комнат", allow_empty=True, maximum=100)
            if price_from and price_to and price_from > price_to:
                raise ValueError("«Цена от» не может быть больше «Цена до».")
            if area_from and area_to and area_from > area_to:
                raise ValueError("«Площадь от» не может быть больше «Площадь до».")
            params = (v["district"] or None, price_from, price_to, area_from, area_to, rooms)

            def work(cursor):
                if record:
                    cursor.execute("""
                        update public.client_requirement
                        set district = %s, price_from = %s, price_to = %s,
                            area_from = %s, area_to = %s, room_count = %s
                        where requirement_id = %s returning requirement_id
                    """, (*params, record[0]))
                else:
                    cursor.execute("""
                        insert into public.client_requirement
                            (client_id, district, price_from, price_to, area_from, area_to, room_count)
                        values (%s, %s, %s, %s, %s, %s, %s) returning requirement_id
                    """, (client_id, *params))
                if cursor.fetchone() is None:
                    raise ValueError("Запись недоступна для изменения.")

            run_in_transaction(work)
            return "Требования сохранены."

        initial = {}
        if record:
            initial = {"district": record[3], "price_from": record[4], "price_to": record[5],
                       "area_from": record[6], "area_to": record[7], "room_count": record[8]}
        dialog = FormDialog(
            window, "Требования клиента",
            [("client", "Клиент", "choice"), ("district", "Район (необязательно)", "combo"),
             ("price_from", "Цена от", "text"), ("price_to", "Цена до", "text"),
             ("area_from", "Площадь от", "text"), ("area_to", "Площадь до", "text"),
             ("room_count", "Количество комнат", "text")],
            submit, initial=initial, geometry="480x680", on_done=window.reload,
        )
        dialog.set_choices("client", clients, select=record[1] if record else None, locked=bool(record))
        dialog.set_suggestions("district", districts)

    if session.is_realtor:
        window.add_button("Добавить", lambda: form())

        def edit():
            record = window.selected("Выберите требование.")
            if record:
                form(record)

        window.add_button("Редактировать", edit)


#  показы 
def open_schedule_viewing(app):
    try:
        clients = load_client_options()
        properties = load_property_options(only_available=True)
    except Exception as error:
        report_error("Не удалось загрузить данные", error, app.root)
        return
    if not clients or not properties:
        messagebox.showinfo(
            "Нет данных", "Для назначения показа нужны ваш клиент и доступный объект.", parent=app.root
        )
        return

    def submit(v):
        if v["client"] is None or v["property"] is None:
            raise ValueError("Выберите клиента и объект недвижимости.")
        scheduled_at = parse_datetime(v["when"])
        if scheduled_at <= datetime.now():
            raise ValueError("Дата показа должна быть в будущем.")

        matching = {row[0] for row in query(
            "select property_id from public.find_matching_properties(%s)", (v["client"],)
        )}
        if v["property"] not in matching and not messagebox.askyesno(
            "Несоответствие требованиям",
            "Объект не соответствует требованиям клиента, либо требования не указаны.\n\n"
            "Всё равно назначить показ?", parent=dialog,
        ):
            raise Aborted

        call_procedure("schedule_viewing", v["client"], v["property"], scheduled_at)
        return "Показ назначен."

    default = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    dialog = FormDialog(
        app.root, "Назначение показа",
        [("client", "Клиент", "choice"), ("property", "Недвижимость", "choice"),
         ("when", "Дата и время (ГГГГ-ММ-ДД ЧЧ:ММ)", "text")],
        submit, initial={"when": default.strftime("%Y-%m-%d %H:%M")},
        submit_text="Назначить показ", geometry="520x380",
    )
    dialog.set_choices("client", clients)
    dialog.set_choices("property", properties)


def open_viewings(app):
    def loader():
        return query("""
            select v.viewing_id,
                   coalesce(c.full_name, 'Клиент №' || v.client_id),
                   coalesce(p.address, 'Объект №' || v.property_id),
                   coalesce(e.full_name, 'Сотрудник №' || v.employee_id),
                   v.scheduled_at, v.status, v.result, v.client_decision, v.comment
            from public.viewing v
            left join public.client c on c.client_id = v.client_id
            left join public.property p on p.property_id = v.property_id
            left join public.employee e on e.employee_id = v.employee_id
            order by v.scheduled_at desc
        """)

    def to_row(r):
        return (r[0], r[1], r[2], r[3], format_dt(r[4]), label_of(VIEWING_STATUS, r[5]),
                text_or_dash(r[6]), text_or_dash(r[7]), text_or_dash(r[8]))

    window = TableWindow(
        app.root, "Показы недвижимости",
        [("id", "ID", 50), ("client", "Клиент", 170), ("property", "Недвижимость", 230),
         ("employee", "Риелтор", 150), ("when", "Дата и время", 130), ("status", "Статус", 100),
         ("result", "Результат", 130), ("decision", "Решение клиента", 140), ("comment", "Комментарий", 160)],
        loader, to_row, geometry="1250x560", status_filter=(5, VIEWING_STATUS),
    )

    def record_result():
        record = window.selected("Выберите показ.")
        if record is None:
            return
        viewing_id, scheduled_at, status = record[0], record[4], record[5]
        if status != "scheduled":
            messagebox.showwarning("Недоступно", "Результат этого показа уже зафиксирован.", parent=window)
            return

        def submit(v):
            new_status = v["status"]
            if new_status is None:
                raise ValueError("Выберите итог показа.")
            result = v["result"]
            decision = v["decision"]
            if new_status == "completed":
                result = require_text(result, "Результат", 150)
                decision = require_text(decision, "Решение клиента", 150)
                if scheduled_at > datetime.now() and not messagebox.askyesno(
                    "Показ ещё не наступил",
                    "Время показа в будущем. Зафиксировать его как проведённый?", parent=dialog,
                ):
                    raise Aborted
            if len(result) > 150 or len(decision) > 150:
                raise ValueError("Результат и решение клиента - не более 150 символов.")

            def work(cursor):
                cursor.execute("""
                    update public.viewing
                    set status = %s, result = %s, client_decision = %s, comment = %s
                    where viewing_id = %s and status = 'scheduled'
                    returning viewing_id
                """, (new_status, result or None, decision or None, v["comment"] or None, viewing_id))
                if cursor.fetchone() is None:
                    raise ValueError("Показ уже обработан или недоступен.")

            run_in_transaction(work)
            return "Результат показа сохранён."

        dialog = FormDialog(
            window, f"Результат показа №{viewing_id}",
            [("status", "Итог показа", "choice"), ("result", "Результат (обязательно для проведённого)", "text"),
             ("decision", "Решение клиента (обязательно для проведённого)", "text"),
             ("comment", "Комментарий", "text")],
            submit, geometry="500x480", on_done=window.reload,
        )
        dialog.set_choices(
            "status", {VIEWING_STATUS["completed"]: "completed", VIEWING_STATUS["cancelled"]: "cancelled"},
            select="completed",
        )

    if session.is_realtor:
        window.add_button("Зафиксировать результат", record_result)


#  сделки 

def open_deal_form(app):
    try:
        clients = load_client_options()
        properties = load_property_options(only_available=True)
    except Exception as error:
        report_error("Не удалось загрузить данные", error, app.root)
        return
    if not clients or not properties:
        messagebox.showinfo(
            "Нет данных", "Для открытия сделки нужны ваш клиент и доступный объект.", parent=app.root
        )
        return

    def submit(v):
        if v["client"] is None or v["property"] is None:
            raise ValueError("Выберите клиента и объект недвижимости.")
        if not messagebox.askyesno(
            "Подтверждение", "Открыть сделку? Объект будет зарезервирован.", parent=dialog
        ):
            raise Aborted
        call_procedure("open_deal", v["client"], v["property"])
        return "Сделка открыта, объект зарезервирован."

    dialog = FormDialog(
        app.root, "Открытие сделки",
        [("client", "Клиент (покупатель)", "choice"), ("property", "Недвижимость", "choice")],
        submit, submit_text="Открыть сделку", geometry="520x330", on_done=app.refresh_catalog,
    )
    dialog.set_choices("client", clients)
    dialog.set_choices("property", properties)


def open_deals(app):
    def loader():
        return query("""
            select d.deal_id,
                   coalesce(c.full_name, 'Клиент №' || d.client_id),
                   coalesce(p.address, 'Объект №' || d.property_id),
                   coalesce(e.full_name, 'Сотрудник №' || d.employee_id),
                   d.opened_at, d.stage, d.closed_at, d.final_price, d.result
            from public.deal d
            left join public.client c on c.client_id = d.client_id
            left join public.property p on p.property_id = d.property_id
            left join public.employee e on e.employee_id = d.employee_id
            order by d.opened_at desc, d.deal_id desc
        """)

    def to_row(r):
        return (r[0], r[1], r[2], r[3], format_dt(r[4]), label_of(DEAL_STAGE, r[5]),
                format_dt(r[6]), format_price(r[7]), label_of(DEAL_RESULT, r[8]))

    window = TableWindow(
        app.root, "Сделки",
        [("id", "ID", 50), ("client", "Клиент", 170), ("property", "Недвижимость", 220),
         ("employee", "Риелтор", 150), ("opened", "Открыта", 130), ("stage", "Этап", 170),
         ("closed", "Завершена", 130), ("price", "Итоговая цена", 120), ("result", "Результат", 100)],
        loader, to_row, geometry="1300x560", status_filter=(5, DEAL_STAGE),
    )

    def run(procedure, confirm_text, success_text, required_stage, wrong_stage_text, *extra):
        record = window.selected("Выберите сделку.")
        if record is None:
            return
        deal_id, stage = record[0], record[5]
        if stage not in required_stage:
            messagebox.showwarning("Недоступно", wrong_stage_text, parent=window)
            return
        if not messagebox.askyesno("Подтверждение", confirm_text.format(deal_id), parent=window):
            return
        try:
            call_procedure(procedure, deal_id, *extra)
        except Exception as error:
            report_error("Ошибка операции со сделкой", error, window)
            return
        messagebox.showinfo("Готово", success_text.format(deal_id), parent=window)
        window.reload()
        app.refresh_catalog()

    def advance():
        run("advance_deal", "Перевести сделку №{} на оформление документов?",
            "Сделка №{} переведена на оформление документов.",
            ("negotiation",), "Перевести можно только сделку на этапе переговоров.")

    def cancel():
        run("cancel_deal", "Отменить сделку №{}?\nОбъект снова станет доступным.",
            "Сделка №{} отменена.", ("negotiation", "documents"),
            "Можно отменить только активную сделку.")

    def close():
        record = window.selected("Выберите сделку.")
        if record is None:
            return
        if record[5] != "documents":
            messagebox.showwarning(
                "Недоступно", "Завершить можно только сделку на этапе оформления документов.", parent=window
            )
            return
        text = simpledialog.askstring(
            "Завершение сделки", "Итоговая стоимость продажи, руб.:", parent=window
        )
        if text is None:
            return
        try:
            price = parse_decimal(text, "Итоговая стоимость")
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=window)
            return
        deal_id = record[0]
        if not messagebox.askyesno(
            "Подтверждение",
            f"Завершить сделку №{deal_id} по цене {format_price(price)} руб.?\n"
            "Объект получит статус «Продан».", parent=window,
        ):
            return
        try:
            call_procedure("close_deal", deal_id, price)
        except Exception as error:
            report_error("Ошибка завершения сделки", error, window)
            return
        messagebox.showinfo("Готово", f"Сделка №{deal_id} завершена.", parent=window)
        window.reload()
        app.refresh_catalog()

    if session.is_realtor:
        window.add_button("К оформлению документов", advance)
        window.add_button("Завершить сделку", close)
        window.add_button("Отменить сделку", cancel)


#  переназначение ответственного (руководитель) 

def open_reassignment(app):
    entity_types = {"Клиент": "client", "Недвижимость": "property", "Сделка (активная)": "deal"}
    queries = {
        "client": """
            select c.client_id,
                   c.full_name || ' (ID: ' || c.client_id || ') - сейчас: ' || coalesce(e.full_name, '?')
            from public.client c left join public.employee e on e.employee_id = c.responsible_employee_id
            order by c.full_name
        """,
        "property": """
            select p.property_id,
                   p.address || ' (ID: ' || p.property_id || ') - сейчас: ' || coalesce(e.full_name, '?')
            from public.property p left join public.employee e on e.employee_id = p.responsible_employee_id
            order by p.address
        """,
        "deal": """
            select d.deal_id,
                   'Сделка №' || d.deal_id || ': ' || c.full_name || ' - ' || p.address
                   || ' - сейчас: ' || coalesce(e.full_name, '?')
            from public.deal d
            join public.client c on c.client_id = d.client_id
            join public.property p on p.property_id = d.property_id
            left join public.employee e on e.employee_id = d.employee_id
            where d.stage in ('negotiation', 'documents')
            order by d.deal_id
        """,
    }

    try:
        realtors = {
            f"{name} (ID: {eid})": eid
            for eid, name in query("""
                select employee_id, full_name from public.employee
                where role = 'realtor' and is_active order by full_name
            """)
        }
    except Exception as error:
        report_error("Не удалось загрузить сотрудников", error, app.root)
        return

    def submit(v):
        if v["entity"] is None or v["record"] is None or v["realtor"] is None:
            raise ValueError("Заполните все поля.")
        if not messagebox.askyesno("Подтверждение", "Переназначить ответственного?", parent=dialog):
            raise Aborted
        call_procedure("reassign_responsible", v["entity"], v["record"], v["realtor"])
        return "Ответственный переназначен, изменение записано в историю."

    def on_entity_selected(event=None):
        entity = dialog.values()["entity"]
        try:
            options = {label: rid for rid, label in query(queries[entity])}
        except Exception as error:
            report_error("Не удалось загрузить записи", error, dialog)
            return
        dialog.set_choices("record", options)

    dialog = FormDialog(
        app.root, "Переназначение ответственного",
        [("entity", "Тип записи", "choice"), ("record", "Запись", "choice"),
         ("realtor", "Новый ответственный риелтор", "choice")],
        submit, submit_text="Переназначить", geometry="680x400",
    )
    dialog.set_choices("entity", entity_types)
    dialog.set_choices("realtor", realtors)
    dialog.widgets["entity"].bind("<<ComboboxSelected>>", on_entity_selected)


#  история изменений 

def open_history(app):
    try:
        employee_names = {eid: name for eid, name in query(
            "select employee_id, full_name from public.employee"
        )}
    except Exception:
        employee_names = {}

    def loader():
        return query("""
            select h.history_id, h.changed_at, h.author_employee_id, e.full_name,
                   h.property_id, h.client_id, h.deal_id,
                   h.field_name, h.change_type, h.old_value, h.new_value
            from public.history_record h
            left join public.employee e on e.employee_id = h.author_employee_id
            order by h.changed_at desc, h.history_id desc
        """)

    def object_label(property_id, client_id, deal_id):
        if property_id is not None:
            return f"Объект №{property_id}"
        if client_id is not None:
            return f"Клиент №{client_id}"
        if deal_id is not None:
            return f"Сделка №{deal_id}"
        return EMPTY

    def value_label(field, value):
        if value is None:
            return EMPTY
        if field == "status":
            return label_of(PROPERTY_STATUS, value)
        if field == "stage":
            return label_of(DEAL_STAGE, value)
        if field == "result":
            return label_of(DEAL_RESULT, value)
        if field in ("price", "final_price"):
            try:
                return format_price(Decimal(value))
            except InvalidOperation:
                return value
        if field in ("responsible_employee_id", "employee_id"):
            try:
                return employee_names.get(int(value), f"Сотрудник №{value}")
            except ValueError:
                return value
        return value

    def to_row(r):
        (hid, changed_at, author_id, author, property_id, client_id, deal_id,
         field, change_type, old, new) = r
        return (hid, format_dt(changed_at, True), author or f"Сотрудник №{author_id}",
                object_label(property_id, client_id, deal_id),
                label_of(HISTORY_FIELD, field), label_of(HISTORY_CHANGE, change_type),
                value_label(field, old), value_label(field, new))

    # Окно только читает историю: кнопок изменения и удаления нет (NFR-06)
    TableWindow(
        app.root, "История изменений",
        [("id", "ID", 60), ("when", "Дата изменения", 150), ("author", "Сотрудник", 170),
         ("object", "Объект", 120), ("field", "Поле", 140), ("type", "Операция", 100),
         ("old", "Было", 190), ("new", "Стало", 190)],
        loader, to_row, geometry="1300x580",
    )


#  сводный отчёт (руководитель) 

def open_manager_report(app):
    if not session.is_manager:
        messagebox.showwarning("Доступ запрещён", "Отчёт доступен руководителю.", parent=app.root)
        return

    window = tk.Toplevel(app.root)
    window.title("Сводный отчёт")
    window.geometry("760x640")
    window.transient(app.root)
    frame = ttk.Frame(window, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Сводный отчёт агентства", font=("Arial", 16, "bold")).pack(anchor="w", pady=(0, 12))

    period = ttk.Frame(frame)
    period.pack(fill="x", pady=6)
    today = date.today()
    begin = tk.StringVar(value=today.replace(day=1).isoformat())
    finish = tk.StringVar(value=today.isoformat())
    ttk.Label(period, text="С").pack(side="left")
    ttk.Entry(period, textvariable=begin, width=14).pack(side="left", padx=8)
    ttk.Label(period, text="По").pack(side="left")
    ttk.Entry(period, textvariable=finish, width=14).pack(side="left", padx=8)

    output = tk.Text(frame, wrap="word", font=("Consolas", 11), state="disabled")
    output.pack(fill="both", expand=True, pady=10)

    def calculate():
        try:
            start = parse_date(begin.get(), "С")
            end = parse_date(finish.get(), "По")
            if start > end:
                raise ValueError("Дата начала позже даты окончания.")
        except ValueError as error:
            messagebox.showwarning("Неверный период", str(error), parent=window)
            return
        end_exclusive = end + timedelta(days=1)
        period_args = (start, end_exclusive)

        try:
            properties = query("select status, count(*) from public.property group by status")
            viewings = query("""
                select status, count(*) from public.viewing
                where scheduled_at >= %s and scheduled_at < %s group by status
            """, period_args)
            opened = query("""
                select stage, count(*) from public.deal
                where opened_at >= %s and opened_at < %s group by stage
            """, period_args)
            closed_count, closed_sum = query("""
                select count(*), coalesce(sum(final_price), 0) from public.deal
                where stage = 'closed' and closed_at >= %s and closed_at < %s
            """, period_args)[0]
            cancelled_count = query("""
                select count(*) from public.deal
                where stage = 'cancelled' and closed_at >= %s and closed_at < %s
            """, period_args)[0][0]
        except Exception as error:
            report_error("Ошибка формирования отчёта", error, window)
            return

        def lines(rows, mapping, order):
            data = {key: count for key, count in rows}
            return [f"  {mapping[key]}: {data.get(key, 0)}" for key in order]

        active = sum(count for status, count in properties if status in ("available", "reserved"))
        text = [
            f"Период: {start} - {end}", "",
            "ОБЪЕКТЫ (на текущий момент)",
            f"  Активных объектов (доступны + зарезервированы): {active}",
            *lines(properties, PROPERTY_STATUS, PROPERTY_STATUS), "",
            "ПОКАЗЫ С ДАТОЙ В ПЕРИОДЕ",
            *lines(viewings, VIEWING_STATUS, VIEWING_STATUS), "",
            "СДЕЛКИ, ОТКРЫТЫЕ В ПЕРИОДЕ (по текущему этапу)",
            *lines(opened, DEAL_STAGE, DEAL_STAGE), "",
            "ИТОГИ СДЕЛОК, ЗАВЕРШЁННЫХ В ПЕРИОДЕ",
            f"  Успешных продаж: {closed_count}",
            f"  Сумма продаж: {format_price(closed_sum)} руб.",
            f"  Отменённых сделок: {cancelled_count}",
        ]
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("1.0", "\n".join(text))
        output.configure(state="disabled")

    ttk.Button(period, text="Сформировать", command=calculate).pack(side="left", padx=12)
    calculate()



# 6.  вход и главное окно

class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.catalog_records = {}
        self.client_options = {}
        self.show_login()

    def run(self):
        self.root.mainloop()

    def clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    #  вход / выход 

    def show_login(self):
        self.clear()
        self.root.title("Авторизация - Агентство недвижимости")
        self.root.geometry("420x320")
        self.root.resizable(False, False)

        frame = ttk.Frame(self.root, padding=30)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Вход в систему", font=("Arial", 17, "bold")).pack(pady=(0, 25))
        ttk.Label(frame, text="Логин:").pack(anchor="w")
        self.username_entry = ttk.Entry(frame, width=35)
        self.username_entry.pack(fill="x", pady=(5, 15))
        ttk.Label(frame, text="Пароль:").pack(anchor="w")
        self.password_entry = ttk.Entry(frame, show="*", width=35)
        self.password_entry.pack(fill="x", pady=(5, 20))
        ttk.Button(frame, text="Войти", command=self.login).pack(fill="x")
        self.root.bind("<Return>", lambda event: self.login() if session.connection is None else None)
        self.username_entry.focus()

    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        if not username or not password:
            messagebox.showwarning("Ошибка", "Введите логин и пароль.")
            return
        try:
            session.open(username, password)
        except LoginError as error:
            self.password_entry.delete(0, tk.END)
            messagebox.showerror("Вход невозможен", str(error))
            return
        except Exception:
            self.password_entry.delete(0, tk.END)
            messagebox.showerror(
                "Ошибка авторизации",
                "Не удалось войти. Проверьте логин, пароль и доступность сервера БД.",
            )
            return
        self.show_main()

    def logout(self):
        for child in list(self.root.winfo_children()):
            if isinstance(child, tk.Toplevel):
                child.destroy()
        session.close()
        self.show_login()

    def on_close(self):
        session.close()
        self.root.destroy()

    #  главное окно 

    def show_main(self):
        self.clear()
        self.root.unbind("<Return>")
        self.root.title("Агентство недвижимости - Главная")
        self.root.geometry("1120x740")
        self.root.resizable(True, True)

        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)

        header = ttk.Frame(frame)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text="Агентство недвижимости", font=("Arial", 18, "bold")).pack(side="left")
        ttk.Label(header, text=f"{session.role_title}: {session.full_name}").pack(side="right")

        actions = ttk.LabelFrame(frame, text="Действия", padding=8)
        actions.pack(fill="x", pady=(0, 10))
        items = [
            ("Клиенты", lambda: open_clients(self)),
            ("Требования клиентов", lambda: open_requirements(self)),
            ("Показы", lambda: open_viewings(self)),
            ("Сделки", lambda: open_deals(self)),
            ("История изменений", lambda: open_history(self)),
        ]
        if session.is_realtor:
            items += [
                ("Назначить показ", lambda: open_schedule_viewing(self)),
                ("Открыть сделку", lambda: open_deal_form(self)),
                ("Изменить стоимость", lambda: edit_property_price(self)),
                ("Добавить объект", lambda: open_add_property(self)),
                ("Новый собственник", lambda: open_owner_form(self.root)),
            ]
        else:
            items += [
                ("Переназначить ответственного", lambda: open_reassignment(self)),
                ("Сводный отчёт", lambda: open_manager_report(self)),
            ]
        items.append(("Выйти", self.logout))
        for col in range(3):
            actions.columnconfigure(col, weight=1, uniform="actions")
        for index, (text, command) in enumerate(items):
            ttk.Button(actions, text=text, command=command).grid(
                row=index // 3, column=index % 3, sticky="ew", padx=4, pady=3
            )

        ttk.Label(frame, text="Каталог недвижимости", font=("Arial", 14, "bold")).pack(anchor="w", pady=(0, 6))

        search = ttk.LabelFrame(frame, text="Поиск по каталогу", padding=10)
        search.pack(fill="x", pady=(0, 6))
        ttk.Label(search, text="Адрес:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        self.address_entry = ttk.Entry(search, width=28)
        self.address_entry.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.address_entry.bind("<Return>", lambda event: self.refresh_catalog())
        ttk.Label(search, text="Район:").grid(row=0, column=2, sticky="w", padx=(0, 6), pady=3)
        self.district_combo = ttk.Combobox(search, state="readonly", width=22, values=[ALL_DISTRICTS])
        self.district_combo.set(ALL_DISTRICTS)
        self.district_combo.grid(row=0, column=3, sticky="ew", pady=3)
        self.district_combo.bind("<<ComboboxSelected>>", lambda event: self.refresh_catalog())
        ttk.Label(search, text="Статус:").grid(row=1, column=0, sticky="w", pady=3)
        self.status_combo = ttk.Combobox(
            search, state="readonly", width=22, values=[ALL_STATUSES] + list(PROPERTY_STATUS.values())
        )
        self.status_combo.set(ALL_STATUSES)
        self.status_combo.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.status_combo.bind("<<ComboboxSelected>>", lambda event: self.refresh_catalog())
        ttk.Button(search, text="Найти", command=self.refresh_catalog).grid(row=1, column=2, sticky="ew", padx=(0, 6))
        ttk.Button(search, text="Сбросить", command=self.reset_search).grid(row=1, column=3, sticky="ew")
        search.columnconfigure(1, weight=1)
        search.columnconfigure(3, weight=1)

        matching = ttk.LabelFrame(frame, text="Подбор недвижимости по требованиям клиента", padding=10)
        matching.pack(fill="x", pady=(0, 6))
        ttk.Label(matching, text="Клиент:").pack(side="left", padx=(0, 10))
        self.client_combo = ttk.Combobox(matching, state="readonly", width=40)
        self.client_combo.pack(side="left", padx=(0, 10))
        ttk.Button(matching, text="Подобрать объекты", command=self.find_matching).pack(side="left", padx=5)
        ttk.Button(matching, text="Обновить клиентов", command=self.reload_clients).pack(side="left", padx=5)

        columns = (
            ("id", "ID", 60), ("address", "Адрес", 260), ("district", "Район", 140),
            ("area", "Площадь, м²", 100), ("rooms", "Комнат", 80), ("price", "Цена, руб.", 130),
            ("status", "Статус", 130), ("req", "ID требования", 110),
        )
        grid = ttk.Frame(frame)
        grid.pack(fill="both", expand=True)
        grid.rowconfigure(0, weight=1)
        grid.columnconfigure(0, weight=1)
        self.catalog = ttk.Treeview(grid, columns=[c[0] for c in columns], show="headings")
        for key, heading, width in columns:
            self.catalog.heading(key, text=heading)
            self.catalog.column(key, width=width, minwidth=50)
        scroll_y = ttk.Scrollbar(grid, orient="vertical", command=self.catalog.yview)
        scroll_x = ttk.Scrollbar(grid, orient="horizontal", command=self.catalog.xview)
        self.catalog.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.catalog.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        self.result_label = ttk.Label(frame, text="")
        self.result_label.pack(anchor="w", pady=(8, 0))

        self.reload_clients()
        self.reload_districts()
        self.refresh_catalog()

    #  каталог

    def reload_clients(self):
        try:
            self.client_options = load_client_options()
        except Exception as error:
            report_error("Не удалось загрузить клиентов", error, self.root)
            return
        if self.client_combo.winfo_exists():
            self.client_combo["values"] = list(self.client_options)
            self.client_combo.set("")

    def reload_districts(self):
        try:
            districts = load_district_names()
        except Exception as error:
            report_error("Не удалось загрузить районы", error, self.root)
            return
        self.district_combo["values"] = [ALL_DISTRICTS] + districts
        if self.district_combo.get() not in self.district_combo["values"]:
            self.district_combo.set(ALL_DISTRICTS)

    def reset_search(self):
        self.address_entry.delete(0, tk.END)
        self.district_combo.set(ALL_DISTRICTS)
        self.status_combo.set(ALL_STATUSES)
        self.refresh_catalog()

    def fill_catalog(self, records, caption):
        """records: (id, адрес, район, площадь, комнат, цена, статус, id_требования)."""
        self.catalog.delete(*self.catalog.get_children())
        self.catalog_records = {}
        for record in records:
            iid = str(len(self.catalog_records))
            self.catalog_records[iid] = record
            pid, address, district, area, rooms, price, status, requirement = record
            self.catalog.insert("", "end", iid=iid, values=(
                pid, address, district, area, rooms, format_price(price),
                label_of(PROPERTY_STATUS, status), text_or_dash(requirement),
            ))
        self.result_label.config(text=f"{caption}: {len(records)}")

    def refresh_catalog(self):
        if not hasattr(self, "catalog") or not self.catalog.winfo_exists():
            return
        sql = ["select property_id, address, district, area, room_count, price, status, null::integer",
               "from public.property"]
        conditions, params = [], []

        address = self.address_entry.get().strip()
        if address:
            escaped = address.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("address ilike %s")
            params.append(f"%{escaped}%")
        district = self.district_combo.get()
        if district and district != ALL_DISTRICTS:
            conditions.append("district = %s")
            params.append(district)
        status = key_of(PROPERTY_STATUS, self.status_combo.get())
        if status:
            conditions.append("status = %s")
            params.append(status)
        if conditions:
            sql.append("where " + " and ".join(conditions))
        sql.append("order by property_id")

        try:
            records = query(" ".join(sql), params)
        except Exception as error:
            report_error("Не удалось загрузить каталог", error, self.root)
            return
        self.fill_catalog(records, "Найдено объектов")

    def find_matching(self):
        client_id = self.client_options.get(self.client_combo.get())
        if client_id is None:
            messagebox.showwarning("Ошибка", "Выберите клиента.", parent=self.root)
            return
        try:
            rows = query("select * from public.find_matching_properties(%s)", (client_id,))
        except Exception as error:
            report_error("Ошибка подбора", error, self.root)
            return
        # функция возвращает: requirement_id, property_id, address, district, area, rooms, price
        records = [(r[1], r[2], r[3], r[4], r[5], r[6], "available", r[0]) for r in rows]
        self.fill_catalog(records, "Подходящих объектов по требованиям клиента")

    def selected_property(self):
        selection = self.catalog.selection()
        if not selection:
            messagebox.showwarning("Ошибка", "Выберите объект в каталоге.", parent=self.root)
            return None
        return self.catalog_records[selection[0]]


def main():
    global APP
    APP = App()
    APP.run()


if __name__ == "__main__":
    main()
