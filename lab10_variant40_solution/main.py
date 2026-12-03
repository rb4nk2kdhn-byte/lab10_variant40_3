import inspect
import json
import math
import re
import sys
import time
from dataclasses import dataclass
from functools import wraps
from typing import Any, Callable


DICTIONARY: dict[str, dict[str, str]] = {
    "groups": {
        "A": "Початковий рівень",
        "B": "Середній рівень",
        "C": "Просунутий рівень",
        "TEAM": "Робоча добірка",
        "CHECK": "На перевірці",
        "NEW": "Нові записи",
    },
    "fields": {
        "id": "Ідентифікатор",
        "group": "Група",
        "a": "Оцінка першого критерію",
        "b": "Оцінка другого критерію",
        "s": "Зважений бал",
    },
}

DATABASE_FILE = "lab10_database.json"
journal: list[tuple[str, bool, float]] = []


@dataclass
class Record:

    id: int
    group: str
    a: int
    b: int


class Registry: #реєстр що зберігає копії записів 

    def __init__(self, records: list[Record]) -> None:
        if not isinstance(records, list) or len(records) > 200:
            raise ValueError("ДАНІ")

        copied_records: list[Record] = []
        used_ids: set[int] = set()

        for record in records:
            if not isinstance(record, Record) or not _valid_record(record):
                raise ValueError("ДАНІ")
            if record.id in used_ids:
                raise ValueError("ДАНІ")

            used_ids.add(record.id)
            copied_records.append(
                Record(record.id, record.group, record.a, record.b)
            )

        self.records: list[Record] = copied_records

    def snapshot(self) -> list[Record]:#повертає незалежний список копій поточних записів
        return [
            Record(record.id, record.group, record.a, record.b)
            for record in self.records
        ]


def _is_int(value: Any) -> bool: # превіряє чи є значення цілим числом, не враховуючи bool  
    return type(value) is int


def _valid_group(group: Any) -> bool: #перевіряє формат коду групи
    return isinstance(group, str) and re.fullmatch(
        r"[A-Z][A-Z0-9_]{0,7}", group
    ) is not None


def _valid_record(record: Record) -> bool:#преревіряє всі поля запису за правилами 
    return (
        _is_int(record.id)
        and 1 <= record.id <= 9999
        and _valid_group(record.group)
        and _is_int(record.a)
        and 0 <= record.a <= 100
        and _is_int(record.b)
        and 0 <= record.b <= 100
    )


def _record_from_json(value: Any) -> Record:#створює запис із json об'єкта або відхиляє його
    if not isinstance(value, dict) or set(value) != {"id", "group", "a", "b"}:
        raise ValueError("ДАНІ")

    record = Record(value["id"], value["group"], value["a"], value["b"])
    if not _valid_record(record):
        raise ValueError("ДАНІ")
    return record


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Недопустима JSON-константа: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]: 
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("ДАНІ")
        result[key] = value
    return result


def load_registry(path: str) -> Registry: #читає json масив і створює реєстр записів record
    with open(path, "r", encoding="utf-8") as file:
        content = file.read()

    try:
        data = json.loads(
            content,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_object,
        )
    except json.JSONDecodeError:
        raise
    except ValueError as error:
        if str(error).startswith("Недопустима JSON-константа:"):
            position = max(0, content.find(str(error).split(": ", 1)[-1]))
            raise json.JSONDecodeError("Некоректна JSON-константа", content, position)
        raise ValueError("ДАНІ") from None

    if not isinstance(data, list):
        raise ValueError("ДАНІ")

    records = [_record_from_json(item) for item in data]
    return Registry(records)


def save_registry(registry: Registry, path: str) -> None:#зписує весь реєстр у json за зростанням ідентифікатора
    records = sorted(registry.records, key=lambda item: item.id)
    data = [
        {"id": item.id, "group": item.group, "a": item.a, "b": item.b}
        for item in records
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def linear_search(records: list[Record], q: int) -> Record | None:#послідовний пошук запису за ідентифікатором
    for record in records:
        if record.id == q:
            return record
    return None


def binary_search(records: list[Record], q: int) -> Record | None:#шукає запис бінарним пошуком у списку упорядкованому за id
    left = 0
    right = len(records) - 1

    while left <= right:
        middle = (left + right) // 2
        current_id = records[middle].id

        if current_id == q:
            return records[middle]
        if current_id < q:
            left = middle + 1
        else:
            right = middle - 1

    return None


def _weighted_score(record: Record) -> int:#обчислює зважений бал з округленням униз 
    return (40 * record.a + 60 * record.b) // 100


def _display_group(code: str, dictionary: dict[str, Any]) -> str:#повертає код групи з назвою зі словника якщо вона є 
    name = dictionary.get("groups", {}).get(code)
    return f"{code} ({name})" if name is not None else code


def analyze(
    registry: Registry,
    group: str,
    threshold: int,
    search_id: int,
    dictionary: dict[str, Any],
) -> list[str]:
    """Аналіз реєстру."""
    linear_result = linear_search(registry.records, search_id)
    sorted_records = sorted(registry.records, key=lambda item: item.id)
    binary_result = binary_search(sorted_records, search_id)

    if linear_result is None:
        if binary_result is not None:
            raise RuntimeError("Результати пошуку не збігаються")
    elif binary_result is None or (
        linear_result.id,
        linear_result.group,
        linear_result.a,
        linear_result.b,
    ) != (
        binary_result.id,
        binary_result.group,
        binary_result.a,
        binary_result.b,
    ):
        raise RuntimeError("Результати пошуку не збігаються")

    fields = dictionary["fields"]
    output: list[str] = []

    if linear_result is None:
        output.append("Запис із заданим ідентифікатором не знайдено.")
    else:
        output.append(
            f"Знайдений запис. {fields['id']} - {linear_result.id}. "
            f"{fields['group']} - {_display_group(linear_result.group, dictionary)}. "
            f"{fields['a']} - {linear_result.a}. {fields['b']} - {linear_result.b}."
        )
        output.append(f"{fields['s']} - {_weighted_score(linear_result)}.")

    selected = [
        record
        for record in registry.records
        if (group == "*" or record.group == group) and record.b >= threshold
    ]
    selected.sort(
        key=lambda item: (_weighted_score(item), item.group, item.id)
    )

    if selected:
        output.append(
            "Відібрані записи - "
            + ", ".join(f"No{record.id}" for record in selected)
            + "."
        )
        total_score = sum(_weighted_score(record) for record in selected)
        output.append(f"Сума показників «{fields['s']}» - {total_score}.")

        group_totals: dict[str, list[int]] = {}
        for record in selected:
            code = record.group
            score = _weighted_score(record)
            if code not in group_totals:
                group_totals[code] = [0, 0, score]
            group_totals[code][0] += 1
            group_totals[code][1] += score
            group_totals[code][2] = max(group_totals[code][2], score)

        for code in sorted(group_totals):
            count, total, maximum = group_totals[code]
            output.append(
                f"Група {_display_group(code, dictionary)}. Записів - {count}. "
                f"Сума показників - {total}. Найбільший показник - {maximum}."
            )
    else:
        output.append("За умовою відбору записів немає.")
        output.append("Сума показників відібраних записів - 0.")
        output.append("Підсумків за групами немає.")

    return output


def _find_record_index(records: list[Record], record_id: int) -> int | None:#повертає позицію запису або none 
    for index, record in enumerate(records):
        if record.id == record_id:
            return index
    return None


def _require_keys(data: dict[str, Any], expected: set[str]) -> bool:
    return set(data) == expected


def _valid_id(value: Any) -> bool:#перевіряє допустимий ідентифікатор
    return _is_int(value) and 1 <= value <= 9999


def apply_command(registry: Registry, raw: str) -> str:
    """Зміна реєстру."""
    if not isinstance(raw, str) or not 1 <= len(raw) <= 1000:
        raise ValueError("ДАНІ")

    try:
        command = json.loads(
            raw,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_object,
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        raise ValueError("ДАНІ") from None

    if not isinstance(command, dict):
        raise ValueError("ДАНІ")

    operation = command.get("op")
    if not isinstance(operation, str) or operation not in {
        "ADD", "ADJUST", "MOVE", "DELETE"
    }:
        raise ValueError("ДАНІ")

    if operation == "ADD":
        if not _require_keys(command, {"op", "record"}):
            raise ValueError("ДАНІ")
        try:
            new_record = _record_from_json(command["record"])
        except (ValueError, TypeError, KeyError):
            raise ValueError("ДАНІ") from None

        if _find_record_index(registry.records, new_record.id) is not None:
            raise ValueError("ДУБЛЬ")
        if len(registry.records) >= 200:
            raise ValueError("МЕЖІ")

        registry.records.append(new_record)
        return "OK"

    if operation == "ADJUST":
        if not _require_keys(command, {"op", "id", "da", "db"}):
            raise ValueError("ДАНІ")
        record_id = command["id"]
        da = command["da"]
        db = command["db"]
        if (
            not _valid_id(record_id)
            or not _is_int(da)
            or not -10000 <= da <= 10000
            or not _is_int(db)
            or not -10000 <= db <= 10000
        ):
            raise ValueError("ДАНІ")

        index = _find_record_index(registry.records, record_id)
        if index is None:
            raise ValueError("НЕМАЄ")

        record = registry.records[index]
        new_a = record.a + da
        new_b = record.b + db
        if not (0 <= new_a <= 100 and 0 <= new_b <= 100):
            raise ValueError("МЕЖІ")

        record.a = new_a
        record.b = new_b
        return "OK"

    if operation == "MOVE":
        if not _require_keys(command, {"op", "id", "group"}):
            raise ValueError("ДАНІ")
        record_id = command["id"]
        new_group = command["group"]
        if not _valid_id(record_id) or not _valid_group(new_group):
            raise ValueError("ДАНІ")

        index = _find_record_index(registry.records, record_id)
        if index is None:
            raise ValueError("НЕМАЄ")

        registry.records[index].group = new_group
        return "OK"

    if not _require_keys(command, {"op", "id"}):
        raise ValueError("ДАНІ")
    record_id = command["id"]
    if not _valid_id(record_id):
        raise ValueError("ДАНІ")

    index = _find_record_index(registry.records, record_id)
    if index is None:
        raise ValueError("НЕМАЄ")

    del registry.records[index]
    return "OK"


def timed(
    label: str,
    log: list[tuple[str, bool, float]],
    clock: Callable[[], float] = time.perf_counter,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:#створює декоратор який вимірює виклик і додає запис до журналу 
    def decorator(function: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = clock()
            success = False
            try:
                result = function(*args, **kwargs)
                success = True
                return result
            finally:
                elapsed_value = clock() - start
                if (
                    isinstance(elapsed_value, bool)
                    or not isinstance(elapsed_value, (int, float))
                    or not math.isfinite(elapsed_value)
                ):
                    elapsed = 0.0
                else:
                    elapsed = max(0.0, float(elapsed_value))
                log.append((label, success, elapsed))

        return wrapper

    return decorator


_original_apply_command = apply_command
apply_command = timed("change", journal)(apply_command)


def check_metadata(original: Callable[..., Any], wrapped: Callable[..., Any]) -> bool:
    try:
        return (
            original.__name__ == wrapped.__name__
            and original.__doc__ == wrapped.__doc__
            and original.__annotations__ == wrapped.__annotations__
            and inspect.signature(original) == inspect.signature(wrapped)
            and getattr(wrapped, "__wrapped__", None) is original
        )
    except (AttributeError, TypeError, ValueError):
        return False


def _state_signature(registry: Registry) -> tuple[tuple[int, str, int, int], ...]:
    return tuple(
        sorted(
            (record.id, record.group, record.a, record.b)
            for record in registry.records
        )
    )


def check_call(
    original: Callable[..., Any],
    wrapped: Callable[..., Any],
    before: Registry,
    after: Registry,
    args: tuple[Any, ...],
    observed: tuple[Any, ...],
) -> bool:#зіставляє результат виклику обгортки з початковою функцією 
    if not check_metadata(original, wrapped):
        return False

    independent_registry = Registry(before.snapshot())
    try:
        original_result = original(independent_registry, *args)
        expected: tuple[Any, ...] = (True, original_result)
    except Exception as error:
        expected = (False, (type(error), str(error)))

    if observed != expected:
        return False

    return _state_signature(independent_registry) == _state_signature(after)


def _journal_entry_is_valid(entry: Any) -> bool:#перевіряє формат одного запису в журналі декораторв 
    return (
        isinstance(entry, tuple)
        and len(entry) == 3
        and entry[0] == "change"
        and type(entry[1]) is bool
        and isinstance(entry[2], (int, float))
        and not isinstance(entry[2], bool)
        and math.isfinite(entry[2])
        and entry[2] >= 0
    )


def main() -> None: 
    journal.clear()

    input_lines = [sys.stdin.readline() for _ in range(4)]
    if any(line == "" for line in input_lines):
        return

    operations_filename = input_lines[0].rstrip("\r\n")
    selected_group = input_lines[1].rstrip("\r\n")
    threshold = int(input_lines[2].strip())
    search_id = int(input_lines[3].strip())

    try:
        registry = load_registry(DATABASE_FILE)
    except FileNotFoundError:
        print("Помилка. Файл бази відсутній.")
        return
    except (json.JSONDecodeError, UnicodeDecodeError):
        print("Помилка. Файл бази містить некоректний JSON.")
        return
    except ValueError:
        print("Помилка. База містить недопустиму структуру або записи.")
        return

    with open(operations_filename, "r", encoding="utf-8") as operations_file:
        operations_text = operations_file.read()

    if operations_text == "":
        commands: list[str] = []
    else:
        commands = operations_text.split("\n")
        if commands and commands[-1] == "" and operations_text.endswith("\n"):
            commands.pop()
        commands = [line[:-1] if line.endswith("\r") else line for line in commands]

    command_output: list[str] = []
    behavior_preserved = True

    for command_number, raw_command in enumerate(commands, start=1):
        before = Registry(registry.snapshot())

        try:
            result = apply_command(registry, raw_command)
            observed: tuple[Any, ...] = (True, result)
            status = result
        except ValueError as error:
            observed = (False, (type(error), str(error)))
            status = str(error)

        after = Registry(registry.snapshot())
        if not check_call(
            _original_apply_command,
            apply_command,
            before,
            after,
            (raw_command,),
            observed,
        ):
            behavior_preserved = False

        if status == "OK":
            command_output.append(f"Команда {command_number} - виконано.")
        elif status == "ДАНІ":
            command_output.append(
                f"Команда {command_number} - відхилено. Некоректні дані команди."
            )
        elif status == "ДУБЛЬ":
            command_output.append(
                f"Команда {command_number} - відхилено. "
                "Запис із таким ідентифікатором уже існує."
            )
        elif status == "НЕМАЄ":
            command_output.append(
                f"Команда {command_number} - відхилено. "
                "Запис із таким ідентифікатором відсутній."
            )
        else:
            command_output.append(
                f"Команда {command_number} - відхилено. "
                "Порушено допустимі межі запису або реєстру."
            )

    save_registry(registry, DATABASE_FILE)

    result_lines = command_output
    result_lines.append(f"У реєстрі записів - {len(registry.records)}.")
    result_lines.extend(
        analyze(registry, selected_group, threshold, search_id, DICTIONARY)
    )

    calls = len(journal)
    valid_entries = sum(1 for entry in journal if _journal_entry_is_valid(entry))

    if calls:
        if behavior_preserved and valid_entries == calls:
            conclusion = "Метадані й поведінку збережено."
        else:
            conclusion = "Метадані або поведінка змінилися."
    else:
        if check_metadata(_original_apply_command, apply_command):
            conclusion = "Метадані збережено."
        else:
            conclusion = "Метадані змінилися."

    result_lines.append(
        f"Перевірка декоратора. Викликів - {calls}. "
        f"Коректних записів журналу - {valid_entries}. {conclusion}"
    )

    sys.stdout.write("\n".join(result_lines) + "\n")


if __name__ == "__main__":
    main()
