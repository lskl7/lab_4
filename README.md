1. Скопируйте `.env` в командной строке Windows (`cmd.exe`):

```bat
copy .env.example .env
```

Вставьте в `.env` токен от BotFather и username GeoNames:

```dotenv
TELEGRAM_BOT_TOKEN=ваш_токен
GEONAMES_USERNAME=ваш_username
DATABASE_PATH=data/users.sqlite3
```

2. Создайте виртуальное окружение:

```bat
py -3.12 -m venv .venv
```

3. Установите зависимости:

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

4. Запустите бота:

```bat
set "PYTHONPATH=src" && .venv\Scripts\python.exe -m city_guide
```
