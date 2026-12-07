# usda-guarantee-check

Catch wrong USDA upfront fees, annual fees, adjusted income and ratios with exact decimal math, no floats.

[![Checks](https://github.com/bde-labs/usda-guarantee-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/usda-guarantee-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/usda-guarantee-check usda-guarantee-check FILE

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/usda-guarantee-check
usda-guarantee-check FILE

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/usda-guarantee-check.git && cd usda-guarantee-check
python3 -B -m usda_guarantee_check samples/loan_clean.json
bash check
```

Output of `python3 -B -m usda_guarantee_check samples/loan_bad.json` (exit code 1):

```text
samples/loan_bad.json upfront-fee info: base 280000.00, total loan 282828.28, fee 2828.28, financed 2828.28, due at closing 0.00
samples/loan_bad.json upfront-fee error: total loan mismatch: expected 282828.28, stated 282800.00
samples/loan_bad.json upfront-fee info: the stated total equals base x (1 + rate), 282800.00; the fee is financed as base / (1 - rate)
samples/loan_bad.json upfront-fee error: upfront fee mismatch: expected 2828.28, stated 2828.00
samples/loan_bad.json upfront-fee error: loan 282828.28 exceeds the value limit 270000.00 plus the financed fee 2828.28
samples/loan_bad.json annual-fee info: first-year annual fee 82.03 a month (start_of_month balances), principal and interest 1695.70
samples/loan_bad.json annual-fee error: first-year monthly fee mismatch: expected 82.03, stated 29.30
samples/loan_bad.json household-income info: gross 92638.80, dependents 3 x 480.00, child care 2400.00, elderly 0.00, medical 0.00, adjusted 88798.80
samples/loan_bad.json household-income error: adjusted income mismatch: expected 88798.80, stated 90000.00
samples/loan_bad.json household-income warn: adjusted income 88798.80 is within 10 percent of the limit 92000.00
...
files: 1, errors: 7, warnings: 1
```

An engineering checker and teaching aid for the USDA Single Family Housing Guaranteed loan math (7 CFR Part 3555 and HB-1-3555), run on made-up households and loans. It gives no eligibility, lending or legal advice and holds no real borrower data. Standard library only, Python 3.9, offline, no floats.

    python3 -B -m usda_guarantee_check FILE...
    bash check

One line per finding, `<file> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 1 on any `error`, 0 otherwise, 2 on malformed input or a float literal. Money and rates are decimal strings. Income limits and HUD-indexed deduction amounts are declared by the caller; nothing is fetched. The fiscal year `FY2027` sets the upfront fee (1.00%) and the annual fee (0.35%).

## Checks

1. `upfront-fee` (HB-1-3555 16.4; 7 CFR 3555.103): base is the purchase price plus eligible costs. Financing the whole fee gives `total = base / (1 - rate)`, a partial amount gives `total = base + financed`, none gives the base; the fee is `total x rate`; rounding follows `settings.rounding` (`cent_half_up` or `dollar_down`). A stated total that is wrong is an `error`, and an `info` line names the base x (1 + rate) result when that was used. A loan above the appraised value (90% for new construction without a warranty) by more than the financed fee is an `error`.
2. `annual-fee` (HB 16.5): the total is amortized at the note rate for 360 months with exact balances; the first 12 start-of-month or end-of-month balances are averaged, times 0.35%, divided by 12, rounded half up to cents.
3. `household-income` (3555.152; HB 9.3): all adults' income counts; an adult full-time student who is not the head or spouse counts only the first 480 of earnings; minors count only other income; foster children count nothing; asset income counts only when net assets exceed 50,000. Deductions come from `deduction_regime`: per dependent (a member with role `other` who is under 18, a full-time student or disabled), child care and disability expenses up to the enabled member's earnings, one elderly or disabled household deduction only when an applicant on the note is 62 or older or disabled, and medical plus disability expenses above the threshold share of income for those households. A wrong stated adjusted income is an `error`, income over the caller's limit is an `error` and within 10 percent of it a `warn`.
4. `ratios` (3555.151; HB 11.2-11.7): repayment income counts parties to the note only. PITI includes HOA and the first-year annual fee. Student loans with no payment count at 0.50% of the balance, revolving debt with no payment at 5%, an installment with 10 or fewer months left and a payment up to 5% of income is omitted, child care and retirement loans are excluded. Over 29/41 is an `error` unless GUS accepted the file or PITI is at most 32, total debt at most 44, every score is at least 680 and a compensating factor is listed. A refinance is reported but not held to 32/44.

Not modelled: property and area eligibility, credit history rules, GUS itself, streamlined-assist refinances, Section 502 Direct loans and loss claims.

## Contributing

Bug reports, new rule ideas and pull requests are welcome. Open an issue at https://github.com/bde-labs/usda-guarantee-check/issues or start a conversation at https://github.com/bde-labs/usda-guarantee-check/discussions. Please use invented data only in issues, samples and tests. Run `bash check` before you open a pull request.
