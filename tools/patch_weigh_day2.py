"""隣の便どうしだけで寄せる（火↔木・木↔土）。人の時間は製造の時間帯 7:00〜16:00 だけ数える（夕方・夜の人は計量しない）。"""
import pathlib
P = pathlib.Path.home() / "dorayama-seizo-app/shift_plan.py"
s = P.read_text()
old = """    a = int(m[1]) * 60 + int(m[2])
    b = int(m[3]) * 60 + int(m[4])
    return max(0, b - a) / 60"""
assert old in s
s = s.replace(old, """    a = max(int(m[1]) * 60 + int(m[2]), 7 * 60)
    b = min(int(m[3]) * 60 + int(m[4]), 16 * 60)
    return max(0, b - a) / 60""")
old2 = """        h = _hours(t)
        if h is None:  # 催事・休み
            continue"""
assert old2 in s
s = s.replace(old2, """        h = _hours(t)
        if not h:  # 催事・休み・製造時間外（夕方・夜）だけの人
            continue""")
old3 = """            if i == j or not t["avgHours"]"""
assert old3 in s
s = s.replace(old3, """            if abs(i - j) != 1 or not t["avgHours"]""")
P.write_text(s)
print("ok")
