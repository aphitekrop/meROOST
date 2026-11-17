"""Анкета профиля, как «Подробная информация» во ВКонтакте.

Все пункты необязательные. У каждого свой уровень доступа (кто видит),
значения хранятся в базе зашифрованными.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    placeholder: str
    max_length: int = 200
    default_visibility: str = "everyone"


FIELDS = [
    FieldDef("city", "Город", "Екатеринбург"),
    FieldDef("hometown", "Родной город", "Где вы выросли"),
    FieldDef("birthday", "День рождения", "12 марта", 40, "friends"),
    FieldDef("languages", "Языки", "Русский, English"),
    FieldDef("work", "Работа или учёба", "Чем вы занимаетесь"),
    FieldDef("interests", "Интересы", "Походы, фотография, настолки", 300),
    FieldDef("music", "Любимая музыка", "Исполнители и жанры", 300),
    FieldDef("films", "Любимые фильмы и сериалы", "", 300),
    FieldDef("books", "Любимые книги", "", 300),
    FieldDef("games", "Любимые игры", ""),
    FieldDef("food", "Любимая еда", "Пельмени, роллы, борщ"),
    FieldDef("pets", "Домашние животные", "Кот, собака, черепаха…", 200, "friends"),
    FieldDef("quote", "Любимая цитата", "", 300),
]

BY_KEY = {f.key: f for f in FIELDS}
ORDER = {f.key: i for i, f in enumerate(FIELDS)}
