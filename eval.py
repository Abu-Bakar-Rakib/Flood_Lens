"""FloodLens eval harness - 20 questions, EN / BN / Banglish.
Pass bar is 80% (16/20). A question passes if the answer mentions the
expected district AND the expected need, or the expected keyword.
Run: python eval.py
"""
from rag_core import answer

QUESTIONS = [
    # English (7)
    ("Which area needs boats most urgently?", "en", "tahirpur", "boat"),
    ("Where is food needed in Sunamganj?", "en", "tahirpur", "food"),
    ("Where is medicine needed?", "en", "dharmapasha", "medicine"),
    ("Which district has the largest flooded area?", "en", "sunamganj", "flooded"),
    ("Where is shelter needed in Sylhet?", "en", "companiganj", "shelter"),
    ("Where is clean water needed?", "en", "jamalganj", "water"),
    ("What is the top need in Tahirpur?", "en", "tahirpur", "boat"),
    # Bangla (7)
    ("Sunamganj e sobcheye beshi ki dorkar?", "bn", "sunamganj", "boat"),
    ("Tahirpur e nouka dorkar keno?", "bn", "tahirpur", "boat"),
    ("Dharmapasha te oshudh dorkar?", "bn", "dharmapasha", "medicine"),
    ("Companiganj e ashroy kothay dorkar?", "bn", "companiganj", "shelter"),
    ("Sylhet e koto area pani te dubse?", "bn", "sylhet", "flooded"),
    ("Jamalganj e khawar pani ase?", "bn", "jamalganj", "water"),
    ("Mohanganj e khabar dorkar?", "bn", "mohanganj", "food"),
    # Banglish (6)
    ("Tahirpur e ekhon ki dorkar?", "banglish", "tahirpur", "boat"),
    ("Sunamganj e khabar kothay dorkar?", "banglish", "sunamganj", "food"),
    ("Gowainghat e nouka lagbe?", "banglish", "gowainghat", "boat"),
    ("Kanaighat e oshudh dorkar?", "banglish", "kanaighat", "medicine"),
    ("Companiganj e khabar dorkar?", "banglish", "companiganj", "food"),
    ("Sylhet e sobcheye kharap obostha kothay?", "banglish", "sylhet", "companiganj"),
]


def run():
    passed = 0
    per_lang = {}
    for q, lang, exp_district, exp_need in QUESTIONS:
        result = answer(q)
        text = result["answer"].lower()
        ok = exp_district in text and (exp_need in text or exp_need == "flooded" and "flood" in text)
        # flooded questions: district + a number / flood mention is enough
        if exp_need == "flooded":
            ok = exp_district in text and ("flood" in text or "km2" in text)
        per_lang.setdefault(lang, [0, 0])
        per_lang[lang][1] += 1
        if ok:
            passed += 1
            per_lang[lang][0] += 1
        print(f"{'PASS' if ok else 'FAIL'} [{lang}] {q} -> conf {result['confidence']}")
    print(f"\n{passed}/{len(QUESTIONS)} passed = {passed / len(QUESTIONS) * 100:.0f}%")
    for lang, (p, t) in per_lang.items():
        print(f"  {lang}: {p}/{t}")
    print("GATE: PASS" if passed >= 16 else "GATE: FAIL (need 16/20)")


if __name__ == "__main__":
    run()
