import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from city_guide.domain.models import City, Settings


class SQLiteUsers:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        with self.connection:
            self.connection.executescript("""
                CREATE TABLE IF NOT EXISTS settings (
                    user_id INTEGER PRIMARY KEY,
                    country TEXT,
                    rating_limit INTEGER NOT NULL DEFAULT 5
                        CHECK (rating_limit IN (3, 5, 10))
                );
                CREATE TABLE IF NOT EXISTS favorites (
                    user_id INTEGER NOT NULL,
                    city_id INTEGER NOT NULL,
                    city_json TEXT NOT NULL,
                    PRIMARY KEY (user_id, city_id)
                );
            """)

    def settings(self, user_id: int) -> Settings:
        row = self.connection.execute(
            "SELECT country, rating_limit FROM settings WHERE user_id = ?", (user_id,)
        ).fetchone()
        return Settings(*row) if row else Settings()

    def save_settings(self, user_id: int, settings: Settings) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO settings VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET "
                "country=excluded.country, rating_limit=excluded.rating_limit",
                (user_id, settings.country, settings.limit),
            )

    def add_favorite(self, user_id: int, city: City) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO favorites VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, city_id) DO UPDATE SET "
                "city_json=excluded.city_json",
                (
                    user_id,
                    city.geoname_id,
                    json.dumps(asdict(city), ensure_ascii=False),
                ),
            )

    def favorites(self, user_id: int) -> list[City]:
        rows = self.connection.execute(
            "SELECT city_json FROM favorites WHERE user_id = ? ORDER BY city_id",
            (user_id,),
        ).fetchall()
        return [City(**json.loads(row[0])) for row in rows]

    def remove_favorite(self, user_id: int, city_id: int) -> None:
        with self.connection:
            self.connection.execute(
                "DELETE FROM favorites WHERE user_id = ? AND city_id = ?",
                (user_id, city_id),
            )

    def close(self) -> None:
        self.connection.close()
