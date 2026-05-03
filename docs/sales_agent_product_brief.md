# Transparent DCF AI: Sales Agent Product Brief

## One-Line Pitch

Transparent DCF AI helps finance teams, analysts, students, founders, and investment professionals build discounted cash flow valuations from plain-English prompts while showing exactly where the assumptions, data, and reasoning came from.

## Executive Summary

Transparent DCF AI is a local valuation workspace for creating and reviewing DCF models. A user can type a request such as "Value Apple" or "Value Apple assuming very high AI-driven growth," and the product builds a valuation dashboard with final values, assumptions, a DCF table, sensitivity analysis, raw data, and source explanations.

The product is not positioned as a black-box AI that magically predicts stock prices. Its main value is transparency. It turns a valuation conversation into a structured model, keeps the math deterministic, and makes the underlying assumptions inspectable. Each important number is paired with its source, method, reasoning, confidence level, and any warnings.

For a sales conversation, the simplest framing is:

"This is an AI-assisted valuation workspace that gives you speed without losing auditability."

## The Problem It Solves

Most valuation work has three recurring problems:

1. Spreadsheets are flexible but slow to build, easy to break, and hard to explain after the fact.
2. Generic AI tools can write valuation narratives, but they often invent assumptions or change numbers when the prompt is worded differently.
3. Data sources often disagree, and analysts need a way to see those differences instead of accidentally hiding them.

Transparent DCF AI addresses those issues by creating a valuation workflow that is faster than starting from a blank spreadsheet, more structured than a generic chatbot, and more explainable than a one-click financial estimate.

## Target Buyers And Users

Primary users:

- Equity research analysts who need faster first-pass valuation models.
- Investment banking, corporate finance, and strategy teams that need scenario analysis.
- Startup founders and operators preparing valuation narratives.
- Finance students and educators who need to understand how assumptions drive value.
- Independent investors who want a more disciplined process than ad hoc spreadsheet edits.

Best-fit buyer profile:

- Teams that care about both speed and defensibility.
- Users who need to explain a valuation to another person.
- Users who want AI assistance but do not want AI to silently invent the model.

Less ideal fit:

- A buyer looking for a trading signal engine.
- A buyer who wants a fully automated investment recommendation with no review.
- A buyer who needs institutional-grade paid data feeds already licensed and integrated on day one.

## What The Product Does

Transparent DCF AI lets users:

- Start a valuation from a plain-English chat prompt.
- Resolve the company, ticker, scenario style, valuation date, and projection period.
- Fetch company financials and market data.
- Build a DCF valuation using a deterministic valuation engine.
- Generate traceable assumptions for revenue growth, margins, tax rate, reinvestment, WACC, and terminal growth.
- See final intrinsic value per share, enterprise value, and equity value.
- Review the projected DCF table year by year.
- Inspect assumption sources and reasoning through question-mark explainers.
- Compare valuation sensitivity across WACC and terminal growth changes.
- View raw historical financials and market data used in the model.
- Export the valuation to Excel.
- Continue the valuation through chat, apply scenario changes, and restore prior checkpoints.

## How The Product Works In Plain English

The product follows a controlled workflow:

1. The user asks for a valuation in normal language.
2. The app interprets the request and identifies the company, ticker, scenario, provider, and projection period.
3. The app fetches financial and market data from configured public data sources.
4. The app creates assumptions using historical performance, market context, industry context, analyst-style revenue checks, and scenario rules.
5. The DCF engine calculates the valuation.
6. The dashboard presents final values, assumptions, sensitivity, raw data, and warnings.
7. The user can ask follow-up questions or change assumptions, and the app keeps checkpoints so prior versions are recoverable.

The sales-friendly point: AI helps the user communicate naturally, but the valuation engine and assumption policy remain structured and explainable.

## Where The Assumptions Come From

This is one of the most important parts of the pitch.

Transparent DCF AI does not rely on a generic AI model to freely invent valuation assumptions. The product derives assumptions from defined inputs and labels the origin of each one.

### Revenue Growth

Revenue growth is built from several layers:

- Historical revenue growth from the company's past financials.
- Industry or sector growth benchmarks.
- Segment or business-line frameworks when available.
- The user's scenario intent, such as base case, high growth, or more conservative assumptions.
- Source-backed event signals, such as product launches, AI investments, data center expansion, or other business events when relevant public sources mention them.
- Analyst forecast checks from public web sources when usable numbers can be parsed.

The product then creates a year-by-year revenue growth path. Growth typically starts from a blended near-term anchor and fades toward terminal growth over the projection period.

Sales explanation:

"Instead of saying 'AI thinks growth should be 8%,' the product shows the building blocks: historical growth, industry context, segment context, analyst checks, and any event-based uplift."

### WACC

WACC is derived from recognizable finance inputs:

- Risk-free rate.
- Equity risk premium.
- Company beta.
- Cost of debt.
- Tax rate.
- Market-based equity and debt weights.

The product can adjust the equity risk premium based on the scenario bucket, but it still exposes the adjustment. For example, if the user asks for a more optimistic or more aggressive scenario, the model records that the scenario affected the WACC policy.

Sales explanation:

"WACC is not hidden inside the model. The user can see the pieces that created it and the scenario adjustment that influenced it."

### Terminal Growth

Terminal growth starts from a macro-style default and is bounded by conservative rules. The product caps terminal growth so it does not exceed reasonable limits, including staying below the risk-free rate and under a configured ceiling.

Sales explanation:

"The product prevents common valuation mistakes, such as using terminal growth assumptions that are too aggressive relative to the discount rate."

### EBIT Margin

EBIT margin is anchored to recent historical company margins. The product uses recent performance and applies bounds so the assumption does not drift into an unrealistic range without being flagged.

Sales explanation:

"Margins are anchored to what the company has actually shown, instead of being guessed from a prompt."

### Tax Rate

The tax rate uses a normalized statutory-style assumption and is bounded by audit constraints.

Sales explanation:

"The model uses a controlled tax assumption and flags values outside a reasonable range."

### Reinvestment Rate

Reinvestment is estimated from the relationship between operating profit after tax and free cash flow, using recent company financials.

Sales explanation:

"The model connects reinvestment needs to the company's actual cash flow pattern."

## Why This Is Different

The strongest differentiators are:

- Plain-English valuation creation: users can start with a natural prompt instead of a blank spreadsheet.
- Traceable assumptions: every important assumption has a source, method, reasoning, and confidence label.
- Prompt stability: similar prompts map into stable scenario buckets so small wording differences do not randomly change the model.
- Deterministic DCF math: the valuation engine calculates values through a structured model instead of letting AI improvise numbers.
- Data quality visibility: the product flags source mismatches, timing issues, and questionable values.
- Scenario checkpoints: users can explore changes and restore prior versions.
- Excel export: users can take the model out of the app for sharing, review, or further analysis.

## Suggested Demo Flow

Use this flow in a sales call:

1. Start with a simple prompt:
   "Value Apple."

2. Show the final values:
   Point to intrinsic value per share, enterprise value, and equity value.

3. Click into assumptions:
   Emphasize that the model explains revenue growth, WACC, margin, tax, reinvestment, and terminal growth.

4. Open a question-mark explainer:
   Show the source, method, reasoning, confidence, inputs, and warnings behind a number.

5. Show the revenue growth path:
   Explain that revenue growth is built from historical data, industry context, segment assumptions, analyst checks, and any source-backed events.

6. Move to the DCF table:
   Show projected revenue, EBIT, NOPAT, free cash flow, and present value.

7. Show sensitivity:
   Explain how the buyer can see how valuation changes when WACC or terminal growth changes.

8. Ask a follow-up:
   "What if AI adoption creates a high-growth scenario?"

9. Show the checkpoint:
   Explain that users can compare scenarios and return to prior versions.

10. Export to Excel:
   Close with the point that the product fits into existing finance workflows rather than replacing them.

## Sales Talk Tracks

For analysts:

"This gives you a faster first-pass DCF while preserving the ability to defend every major assumption."

For finance leaders:

"Your team can explore scenarios faster, but the model still shows the data, logic, and warnings behind the result."

For educators:

"Students can see how a valuation is built instead of only seeing a final answer. The assumptions become teachable."

For founders:

"You can build a valuation narrative around assumptions that are visible, adjustable, and easier to explain to investors."

For AI-skeptical buyers:

"The AI is not the calculator. The AI helps interpret the request and guide the conversation. The valuation is produced by a structured DCF workflow with traceable assumptions."

## Discovery Questions

Use these questions to qualify the buyer:

- How does your team currently build first-pass DCF models?
- How long does it take to move from a company idea to a reviewable valuation?
- When assumptions change, how do you track what changed and why?
- Do you need to explain valuation assumptions to clients, managers, investors, or students?
- How often do you compare scenarios such as base, bullish, conservative, or event-driven cases?
- Are you more concerned with speed, auditability, or consistency?
- What data sources do you rely on today?
- Do users need Excel export for review or approval workflows?

## Common Objections And Responses

### "Is this just ChatGPT for valuation?"

No. The product uses a structured valuation workflow. AI-style interaction helps the user express the request naturally, but the DCF math and assumption generation are controlled, traceable, and auditable.

### "Can I trust the assumptions?"

The product is designed to make assumptions reviewable, not invisible. It shows where assumptions came from, how they were calculated, what confidence level they carry, and whether any warnings were triggered.

### "Does it replace analysts?"

No. It speeds up first-pass modeling, scenario exploration, and assumption review. The analyst still reviews the model, validates the business view, and decides whether the assumptions make sense.

### "What if the data sources disagree?"

The product is built to surface data quality issues instead of hiding them. When sources or timing do not line up, the dashboard can flag those concerns for review.

### "Does the AI make up numbers?"

The product direction is explicitly designed to avoid that. The AI is not supposed to directly invent DCF values. The system interprets the language, applies deterministic assumption policies, calculates the DCF, and then explains the result.

### "Can we use this with our existing workflow?"

Yes. The product includes Excel export so users can share, review, or extend the model outside the app.

## Positioning Statement

Transparent DCF AI is for people who need faster valuation modeling but cannot afford black-box assumptions. It combines conversational input, structured DCF calculation, assumption traceability, data-quality warnings, scenario checkpoints, and Excel export into a single local valuation workspace.

## Key Benefits

- Faster first-pass valuations.
- Easier scenario modeling.
- More consistent assumptions across similar prompts.
- Better visibility into where each assumption came from.
- Fewer hidden data-quality issues.
- Easier review and explanation for stakeholders.
- Familiar export path into Excel.

## Important Boundaries To State Clearly

Sales agents should avoid overclaiming. Use these boundaries:

- The product supports valuation analysis; it is not a guaranteed price prediction tool.
- Outputs should be reviewed by a qualified user before investment or corporate decisions.
- Public data availability can vary by ticker and source.
- Some features depend on optional data or API configuration.
- The value is in speed, structure, transparency, and explainability, not in replacing professional judgment.

## Sample Closing Pitch

"Transparent DCF AI gives your team a faster way to move from investment idea to reviewable valuation. The difference is that it does not hide the assumptions. You can inspect where growth, margins, WACC, terminal growth, and final value came from, adjust the scenario, compare outcomes, and export the model to Excel. It brings AI speed into the valuation process while keeping the model explainable enough for a real finance conversation."
