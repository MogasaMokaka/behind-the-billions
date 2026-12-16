# Case #003 — Visual plan (Claude)

scenes.json is already built by Claude (78 scenes, script 100% verbatim). Use it as is.

| # | Type | On screen | Facts |
|---|---|---|---|
| sc001 | mascot | mascot/pose_shocked.png |  |
| sc002 | bignumber | **€2.2B** · Profit, year to March 2026 (green) | F005 |
| sc003 | mascot | mascot/pose_smug.png |  |
| sc004 | mascot | mascot/pose_investigating.png |  |
| sc005 | image | images/IMG01.png |  |
| sc006 | mascot | mascot/pose_thinking.png |  |
| sc007 | image | images/IMG01.png |  |
| sc008 | mascot | mascot/pose_confused.png |  |
| sc009 | title | Title: **Year to March 2026** | F036 |
| sc010 | bignumber | **€15.5B** · All money coming in (gold) | F001 |
| sc011 | bignumber | **208M** · Passengers in one year (gold) | F007 |
| sc012 | compare | Where the money comes from: Tickets vs Extras | F002, F003, F001 |
| sc013 | image | images/IMG02.png |  |
| sc014 | chart | Money in by country (year to Mar 2026): Italy 3.4, Ireland 0.9 | F023, F047 |
| sc015 | mascot | mascot/pose_investigating.png |  |
| sc016 | title | Title: **One passenger, one seat** |  |
| sc017 | compare | Per passenger: Average ticket vs Cost to fly you | F010, F012 |
| sc018 | bignumber | **-€12** · Ticket gap per passenger (red) | F010, F012 |
| sc019 | bignumber | **€24** · Extras per passenger (gold) | F011 |
| sc020 | bignumber | **€11** · Profit per passenger (green) | F010, F011, F012 |
| sc021 | mascot | mascot/pose_moneybag.png |  |
| sc022 | title | Title: **Fees bring in the profit** | F010, F011, F012 |
| sc023 | image | images/IMG02.png |  |
| sc024 | compare | Extras per passenger: 2017 vs 2026 | F044, F011 |
| sc025 | bignumber | **Nov 2018** · Free big cabin bags ended (gold) | F045 |
| sc026 | image | images/IMG02.png |  |
| sc027 | image | images/IMG03.png |  |
| sc028 | image | images/IMG03.png |  |
| sc029 | mascot | mascot/pose_pointing.png |  |
| sc030 | bignumber | **€36** · Cost per passenger, excluding fuel (gold) | F026, F041 |
| sc031 | chart | Cost per passenger excl. fuel (Ryanair's count): Ryanair 36, Wizz Air 65, easyJet 90, Big airlines 178 | F041 |
| sc032 | mascot | mascot/pose_thinking.png |  |
| sc033 | image | images/IMG06.png |  |
| sc034 | image | images/IMG05.png |  |
| sc035 | bignumber | **Under €9** · Airport costs per passenger (gold) | F049 |
| sc036 | bignumber | **25 min** · Turnaround on the ground (gold) | F019 |
| sc037 | image | images/IMG07.png |  |
| sc038 | title | Title: **How is a €20 seat possible?** |  |
| sc039 | mascot | mascot/pose_thinking.png |  |
| sc040 | compare | Seats filled: Filled vs Break-even | F008, F009 |
| sc041 | image | images/IMG08.png |  |
| sc042 | mascot | mascot/pose_smug.png |  |
| sc043 | image | images/IMG08.png |  |
| sc044 | bignumber | **€63** · Average summer fare (Jul–Sep 2026) (gold) | F050 |
| sc045 | mascot | mascot/pose_investigating.png |  |
| sc046 | image | images/IMG09.png |  |
| sc047 | bignumber | **€3.4B** · Paid for flights not flown yet (gold) | F015 |
| sc048 | bignumber | **€290M** · Interest earned in a year (FY2025) (green) | F051 |
| sc049 | image | images/IMG09.png |  |
| sc050 | bignumber | **€2.1B** · More cash than debt (green) | F016, F039 |
| sc051 | bignumber | **€26** · Fuel per passenger (41% of costs) (gold) | F048, F014, F037 |
| sc052 | image | images/IMG10.png |  |
| sc053 | bignumber | **81%** · Fuel locked in, Oct 2026–Mar 2027 (gold) | F020 |
| sc054 | mascot | mascot/pose_thinking.png |  |
| sc055 | bignumber | **621** · Boeing 737s owned (gold) | F038, F018 |
| sc056 | compare | 150 new Boeing jets: List price vs Ryanair's price | F021, F040 |
| sc057 | image | images/IMG06.png |  |
| sc058 | mascot | mascot/pose_pointing.png |  |
| sc059 | compare | Extras per passenger: Wizz Air vs Ryanair | F042, F011 |
| sc060 | compare | Profit, same year: Wizz Air vs Ryanair | F028, F005 |
| sc061 | mascot | mascot/pose_aha.png |  |
| sc062 | image | images/IMG11.png |  |
| sc063 | bignumber | **1985** · Ryanair's first flights (gold) | F046 |
| sc064 | compare | Cost per passenger excl. fuel: Southwest vs Ryanair | F041 |
| sc065 | mascot | mascot/pose_worried.png |  |
| sc066 | image | images/IMG10.png |  |
| sc067 | image | images/IMG06.png |  |
| sc068 | mascot | mascot/pose_investigating.png |  |
| sc069 | chart | Fines being appealed: Spain (bags) 108, Italy (travel agents) 256 | F034, F033 |
| sc070 | bignumber | **-€1.0B** · Loss in the pandemic year (FY2021) (red) | F024 |
| sc071 | image | images/IMG12.png |  |
| sc072 | bignumber | **300M** · Passenger target by 2034 (gold) | F022 |
| sc073 | mascot | mascot/pose_thinking.png |  |
| sc074 | image | images/IMG02.png |  |
| sc075 | image | images/IMG04.png |  |
| sc076 | bignumber | **€10** · Final profit per passenger (green) | F013 |
| sc077 | image | images/IMG06.png |  |
| sc078 | mascot | mascot/pose_smug.png |  |

Notes for the pipeline:
- Money on screen is in **euros (€)**; captions convert spoken euros (btb/captions/numbers.py now supports `euros`).
- Red only for losses/negative money (sc with -€12 gap and -€1.0B pandemic loss).
- Thumbnails: see packaging.json (A recommended: WHO PAYS FOR €20?). Logo: Ryanair via Wikidata/Commons.
