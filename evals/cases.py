"""评估用例。每个用例是一个最小可运行断言：
- 含 text：对 check() 结果做布尔断言；
- 含 expect_word：对 search() 结果做包含断言。
"""

CASES = [
    {"name": "双押·严格·海港对开场", "text": "海港", "target": "开场", "size": 2, "mode": "strict", "expect_match": True},
    {"name": "双押·同韵部·麦浪对开场", "text": "麦浪", "target": "开场", "size": 2, "mode": "group", "expect_match": True},
    {"name": "相同字尾拒绝·开场对开场", "text": "开场", "target": "开场", "size": 2, "mode": "group", "expect_match": False},
    {"name": "音节不足拒绝·单押三字", "text": "操场", "target": "开场", "size": 3, "mode": "strict", "expect_match": False},
    {"name": "词库检索·同韵部·海港", "target": "开场", "size": 2, "mode": "group", "context": "舞台 表演", "expect_word": "海港"},
    {"name": "词库检索·同韵部·赛场", "target": "开场", "size": 2, "mode": "group", "context": "比赛 运动", "expect_word": "赛场"},
]
