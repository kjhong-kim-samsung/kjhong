"""ID 검사 공통 로직: notes/FEATURE_MAP.md와 테스트 주석의 ID를 견준다(CLAUDE.md 「ID 규칙」).

test_2_ids.py(catalog) · test_3_ids.py(reservations)가 쓴다.

- 매핑의 ID 형식 · 중복, 매핑에 적은 테스트가 실제로 있는지를 본다. 테스트 칸이 빈 행은 건너뛴다.
- 문제 2 · 3의 테스트는 바로 위 주석에 기능 ID와 테스트 ID가 있어야 하고, 매핑과 같아야 한다.
- 문제 1의 테스트는 ID 규칙 전에 만든 것이라 주석에 ID가 없어도 된다. 적혀 있으면 견준다.
"""

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
MAP = APP / "notes" / "FEATURE_MAP.md"

DOMAINS = "CATALOG|PRICING|PICKUP|COMMON"
FEATURE_ID = re.compile(rf"F-({DOMAINS})-(?!000)(\d{{3}})")
TEST_ID = re.compile(rf"T-({DOMAINS})-(?!000)(\d{{3}})-(FUNC|REG|INT|PERF)-(?!000)\d{{3}}")
ENTRY = re.compile(r"(\S+)\s*→\s*`([\w.]+)`")
ANY_FEATURE_ID = re.compile(r"\bF-[A-Z{]\S*?-\d+")
ANY_TEST_ID = re.compile(r"\bT-[A-Z{]\S*?-\d+-[A-Z]+-\d+")


def feature_rows(text):
    """「기능 ID」 표의 행을 칸 목록으로 돌려준다."""
    rows, inside = [], False
    for line in text.splitlines():
        if not line.startswith("|"):
            inside = False
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "기능 ID":
            inside = True
        elif inside and not set(cells[0]) <= set("-: "):
            rows.append(cells)
    return rows


def read_map(text):
    """({테스트 라벨: (테스트 ID, 기능 ID)}, [문제])"""
    tests, errors, features, test_ids = {}, [], set(), set()
    rows = feature_rows(text)
    if not rows:
        errors.append("매핑에 「기능 ID」 표의 행이 없다")
    for cells in rows:
        if len(cells) != 5:
            errors.append(f"칸이 5개가 아닌 행: {cells[0]}")
            continue
        feature, cell = cells[0], cells[3]
        match = FEATURE_ID.fullmatch(feature)
        if not match:
            errors.append(f"기능 ID 형식: {feature}")
        if feature in features:
            errors.append(f"기능 ID 중복: {feature}")
        features.add(feature)
        if not cell:  # 아직 테스트를 만들기 전인 기능
            continue
        for part in cell.split("<br>"):
            entry = ENTRY.fullmatch(part.strip())
            if not entry:
                errors.append(f"{feature}: 「테스트 ID → `이름`」 꼴이 아니다: {part.strip()}")
                continue
            test_id, label = entry.groups()
            found = TEST_ID.fullmatch(test_id)
            if not found:
                errors.append(f"테스트 ID 형식: {test_id}")
            elif match and found.group(1, 2) != match.group(1, 2):
                errors.append(f"{test_id}: 기능 {feature}의 DOMAIN · 번호와 다르다")
            if test_id in test_ids:
                errors.append(f"테스트 ID 중복: {test_id}")
            if label in tests:
                errors.append(f"한 테스트가 두 번 적혔다: {label}")
            test_ids.add(test_id)
            tests[label] = (test_id, feature)
    return tests, errors


def test_comments(app):
    """{테스트 라벨: 바로 위 주석} — <app>/tests의 test_*.py에서 읽는다."""
    found = {}
    for file in sorted((APP / app / "tests").glob("test_*.py")):
        if file.stem.endswith("_ids"):
            continue
        source = file.read_text(encoding="utf-8")
        lines = source.splitlines()
        for cls in (node for node in ast.parse(source).body if isinstance(node, ast.ClassDef)):
            for func in cls.body:
                if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) or not func.name.startswith("test_"):
                    continue
                index = min([func.lineno] + [d.lineno for d in func.decorator_list]) - 2
                comment = []
                while index >= 0 and lines[index].strip().startswith("#"):
                    comment.insert(0, lines[index].strip())
                    index -= 1
                found[f"{app}.tests.{file.stem}.{cls.name}.{func.name}"] = " ".join(comment)
    return found


def check(app, map_text=None):
    """어긋난 곳의 목록. 비어 있으면 통과다."""
    if map_text is None:
        map_text = MAP.read_text(encoding="utf-8")
    tests, errors = read_map(map_text)
    comments = test_comments(app)

    for label in tests:
        if label.startswith(f"{app}.") and label not in comments:
            errors.append(f"매핑에 적은 테스트가 없다: {label}")

    for label, comment in comments.items():
        features = ANY_FEATURE_ID.findall(comment)
        test_ids = ANY_TEST_ID.findall(comment)
        required = re.search(r"\.tests\.test_[23]_", label)
        if not features and not test_ids and not required:
            continue
        if len(features) != 1 or len(test_ids) != 1:
            errors.append(f"주석에 기능 ID와 테스트 ID가 하나씩 있어야 한다: {label}")
        elif label not in tests:
            errors.append(f"매핑에 없는 테스트: {label} ({test_ids[0]})")
        elif tests[label] != (test_ids[0], features[0]):
            errors.append(f"주석과 매핑이 다르다: {label} — 주석 {features[0]} · {test_ids[0]}, 매핑 {tests[label][1]} · {tests[label][0]}")
    return errors
