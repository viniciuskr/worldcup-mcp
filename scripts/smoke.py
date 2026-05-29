import json
from worldcup_mcp import queries

print("== Top 12 artilheiros (all-time) ==")
for r in queries.top_scorers(limit=12):
    print(f"  {r['rank']:2d}. {r['player']:<24} {r['goals']:2d}  {r['years']}")

print("\n== Quem ganhou mais vezes ==")
for r in queries.most_titles():
    print(f"  {r['rank']:2d}. {r['country']:<14} {r['titles']}  {r['years']}")

print("\n== Artilheiro 2018 ==")
for r in queries.top_scorers(limit=3, year=2018):
    print(f"  {r['rank']}. {r['player']} {r['goals']}")

print("\n== Status ==")
print(json.dumps(queries.index_status(), indent=2))
