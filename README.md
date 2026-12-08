# ИС агентства недвижимости

## Развёртывание

1. Создайте пустую базу `real_estate_agency` в PostgreSQL 17. Для контрольного развёртывания используйте отдельный экземпляр PostgreSQL: скрипт ролей создаёт учётные записи на уровне сервера
2. Подключитесь к базе под администратором и последовательно выполните `01_create_tables.sql`, `02_insert_data.sql`, `03_queries.sql`, `04_functions.sql`, `05_procedures.sql`, `06_triggers.sql` и `07_roles.sql` из каталога `sql`. Файл 03 содержит проверочные запросы
3. Задайте локальные пароли для тестовых учётных записей. В psql используйте `\password test_realtor` и `\password test_manager`

## Запуск

В терминале PyCharm, открытом в корне проекта, выполните:

```powershell
python -m pip install -r requirements.txt
python .\app\main.py
```

Нужен Python с Tkinter. Приложение использует PostgreSQL на `localhost:5432` и базу `real_estate_agency`. Эти параметры указаны в `app/database.py`. Логин и пароль вводятся в окне приложения.

