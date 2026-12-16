You are a senior business research analyst preparing a fact base for a data-driven YouTube explainer called "How Ryanair Makes Money With €20 Flights" for the channel Behind the Billions. The audience is US/UK viewers aged 18–40 who are curious but not finance experts. Accuracy matters more than anything: every number will be shown on screen as a chart, and viewers will check.

## Research goal
Explain how Ryanair can sell some flights for under €20 and still be one of the most profitable airlines in the world: where the money really comes from (fares vs extra fees), how it keeps costs so low, and whether the "they make all their money from fees" belief is true.

Company / subject: Ryanair Holdings plc (reports in EUR; fiscal year ends 31 March, e.g. FY2026 = April 2025 to March 2026)

## Source rules (strict)
1. Prefer PRIMARY sources: annual reports, Form 10-K / 20-F and 10-Q filings (SEC EDGAR or the company's investor relations site), official results releases, earnings call transcripts, government or World Bank data.
2. Use reputable news (Reuters, Bloomberg, WSJ, FT, CNBC, AP) only when no primary source exists, and say so.
3. Never use blogs, Medium, Scribd, Reddit, YouTube, content farms or AI-written summary sites.
4. Use the MOST RECENT fiscal year available and state the fiscal year or period for every number.
5. Never invent or estimate a number without labelling it "ESTIMATE" and explaining how.
6. If sources disagree, show both values, both sources, and which you trust more and why.
7. Every fact needs a working source URL. No URL = leave the fact out.
8. Popular claims that are not officially confirmed are labelled "UNCONFIRMED / commonly reported", with where they come from.

## Questions to answer
### A. Where the money comes from
1. Total revenue for the latest year, split by every major income stream (with % share).
2. 10-year history of revenue and of the most important income stream (time series for charts).
3. Profit: operating profit and net profit, latest year and 10-year history.
4. How much the company keeps from each sale (margins) vs 2–3 main competitors, same basis where possible.
5. Revenue by region and by product/segment if disclosed.

### B. The engine
6. Customers / users / subscribers / stores: latest + 10-year history.
7. The key metrics that drive the business (e.g. renewal rate, average spend per user, price changes over time) with dates.
8. The surprising mechanism that makes the model work (the "aha" of the video), backed by numbers.

### C. Where the money goes
9. Biggest costs and how they changed over time.
10. Anything unusual about how the company gets paid vs how it pays others (cash timing, prepayments, subsidies, royalties).

### D. Competition, risks, future
11. Head-to-head numbers vs main competitors.
12. Biggest risks, with sources (keep it factual).
13. What the company says about its plans (official statements only). No stock opinions, no investment advice.

### E. History (short)
14. Founding, key turning points, current leadership (names and roles only).

### F. Ryanair-specific (must answer)
15. Currency: Ryanair reports in EUR. Give every money figure in EUR as reported, plus a USD version with the exchange rate and date used (label it "converted"). State the fiscal-year dates clearly.
16. Scheduled (ticket) revenue vs ancillary revenue (bags, seats, priority, fees, etc.): latest year + 10-year history, and ancillary as % of total.
17. Average fare per passenger and ancillary revenue per passenger, 10-year history.
18. Passengers carried per year (10-year history) and load factor (how full planes are).
19. Cost per passenger, broken down where disclosed (fuel, staff, airport & handling, route charges, aircraft ownership, maintenance, marketing); compare with easyJet, Wizz Air and one legacy airline (e.g. Lufthansa Group or IAG) on the same basis where possible.
20. Profit per passenger (after tax) and the profit margin, 10-year history, including the COVID years.
21. The low-cost machine: one aircraft type (Boeing 737 family), number of aircraft, average aircraft age, turnaround time on the ground, secondary/cheaper airports, airport incentive deals (official statements or reputable reporting only), and direct online sales.
22. Fuel: how much of costs is fuel, and how Ryanair's fuel hedging works (what % hedged, at what price), with dates.
23. Unusual cash mechanics: passengers pay before flying (unearned revenue / deferred revenue), aircraft bought with cash vs loans, and Boeing order terms or delivery delays (official figures only).
24. How many seats are sold at the very cheapest fares (only if officially stated; otherwise say "not disclosed").
25. Key controversies with factual sources: fees and fines from regulators, staff/strikes, refunds; state facts neutrally.
26. Leadership: CEO and Group CEO names and roles only; official growth targets (e.g. passengers by a target year).

## Story material
- 10 "wait, what?" facts a normal viewer would find surprising, each sourced.
- 3 myths about the company and the truth behind them. Must include: "Ryanair makes all its money from fees" and "Ryanair loses money on cheap tickets".
- One-sentence explanation of the business model a 12-year-old would understand.
- 3 opening hooks (each under 20 words) built only from verified facts.

## Output format (follow exactly)
1. Executive summary (max 200 words).
2. Sections A–E answering each numbered question, with fiscal year and source link next to every number.
3. Chart-ready datasets as Markdown tables with clear units (every 10-year series, plus a competitor comparison table).
4. Story material (as above).
5. Fact list as JSON in one code block, exactly this structure per fact:
```json
[
  {
    "id": "F001",
    "claim": "What the number measures, in plain words",
    "value": 0.0,
    "unit": "USD billions",
    "period": "FY2026",
    "source_title": "Company Form 10-K FY2026",
    "source_url": "https://...",
    "source_type": "primary | secondary",
    "confidence": "high | medium | low",
    "status": "confirmed | unconfirmed | estimate",
    "notes": "any caveats"
  }
]
```
6. Conflicts and gaps: every number where sources disagree or data was missing.
7. Source list with titles, URLs and dates accessed.

Be thorough. Depth and accuracy matter more than speed.
