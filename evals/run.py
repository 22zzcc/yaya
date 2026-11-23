"""评估运行器：python -m evals.run"""
from yaya.core.rhyme import check
from yaya.core.tools import registry
from evals.cases import CASES


def main():
    failed = 0
    for case in CASES:
        if "text" in case:
            result = check(case["text"], case["target"], case["size"], case["mode"])
            ok = (result is not None) == case["expect_match"]
            detail = f"check={bool(result)}"
        else:
            result = registry.run("rhyme_search", target=case["target"], size=case["size"],
                                  mode=case["mode"], context=case.get("context", ""))
            words = [item["text"] for item in result["matches"]]
            ok = result["available"] and case["expect_word"] in words
            detail = f"words={words[:5]}"
        print(("PASS" if ok else "FAIL"), case["name"], "-", detail)
        failed += 0 if ok else 1
    print(f"{len(CASES) - failed}/{len(CASES)} 通过")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
