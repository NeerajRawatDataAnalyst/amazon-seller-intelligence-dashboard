"""Generate synthetic Amazon seller data for two fictional clients.

Output files mirror the shape of real Amazon reports so the same SQL could run
on live data pulled through the Selling Partner API (SP-API) and the Amazon
Ads API:

    orders.csv               ~ GET_FLAT_FILE_ALL_ORDERS_DATA_BY_ORDER_DATE_GENERAL
    settlement.csv           ~ GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE_V2
    returns.csv              ~ GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA
    fba_inventory_daily.csv  ~ GET_FBA_MYI_UNSUPPRESSED_INVENTORY_DATA + aged inventory
    sales_traffic_daily.csv  ~ GET_SALES_AND_TRAFFIC_REPORT (by child ASIN, daily)
    ads_campaigns.csv / ads_ad_groups.csv / ads_targets.csv   ~ Ads API entities
    ads_keyword_daily.csv    ~ Sponsored Products targeting report (daily)
    ads_search_terms_weekly.csv ~ Sponsored Products search term report
    listings.csv             ~ Listings Items API (title, bullets, images)
    keyword_universe.csv     ~ keyword research export (search volume)
    keyword_ranks_weekly.csv ~ rank tracker export
    competitor_prices_weekly.csv ~ competitive pricing / tracker export (price, rating, reviews, BSR)
    ads_placement_weekly.csv ~ Sponsored Products campaign report by placement
    reviews_weekly.csv / negative_reviews.csv ~ review tracker export (counts, stars, themes)
    products.csv             ~ seller-maintained product master with landed cost

ALL DATA IS SYNTHETIC. No real seller, brand, ASIN or customer is represented.

Usage:  python data_generation/generate_data.py
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from catalog import CLIENTS, COMPETITOR_BRANDS, IRRELEVANT_TERMS, PRODUCTS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw"
START = date(2025, 12, 1)
END = date(2026, 11, 30)
DAYS = [START + timedelta(days=i) for i in range((END - START).days + 1)]
SESSION_SCALE = 0.25          # keeps file sizes portfolio friendly (~$1M/yr per seller)
LEAD_TIME = 50                # days from PO to units available at FBA
MONTH_FACTOR = {1: .85, 2: .86, 3: .92, 4: .93, 5: .96, 6: .97, 7: 1.02, 8: .97, 9: .95, 10: 1.02, 11: 1.18, 12: 1.28}
DOW_FACTOR = [0.98, 0.97, 0.96, 0.99, 1.02, 1.04, 1.06]
EVENTS = {  # simulated deal events
    **{date(2026, 7, d): 2.1 for d in (14, 15)},                  # summer deal event
    **{date(2026, 10, d): 1.6 for d in (6, 7)},                   # fall deal event
    **{date(2026, 11, d): f for d, f in ((27, 2.0), (28, 1.7), (29, 1.6), (30, 1.9))},  # BFCM
    **{date(2025, 12, 1): 1.8},
}
EVENT_DISCOUNT = {d: 0.20 for d in EVENTS}


def season(d: date, scenario: str) -> float:
    f = MONTH_FACTOR[d.month] * DOW_FACTOR[d.weekday()] * EVENTS.get(d, 1.0)
    if scenario == "seasonal" and d.month in (11, 12):
        f *= 1.55
    if scenario == "seasonal" and d.month in (1, 2):
        f *= 0.8
    return f


def scenario_effects(p: dict, d: date, t: float) -> tuple[float, float]:
    """Return (sessions multiplier, conversion multiplier) for a product/day."""
    s_mult, c_mult = p["growth"] ** t, 1.0
    sc = p["scenario"]
    if sc == "declining_competitor":
        start = date(2026, 9, 1) if p["sku"].startswith("NP") else date(2026, 9, 15)
        if d >= start:
            k = min((d - start).days / 45, 1.0)
            s_mult *= 1 - 0.18 * k
            c_mult *= 1 - 0.38 * k
    if sc == "declining_rank" and d >= date(2026, 8, 15):
        k = min((d - date(2026, 8, 15)).days / 90, 1.0)
        s_mult *= 1 - 0.45 * k
    if sc == "high_returns" and d >= date(2026, 6, 1):
        c_mult *= 0.93
    return s_mult, c_mult


def price_on(p: dict, d: date) -> float:
    price = p["price"]
    if p["scenario"] == "star" and d >= date(2026, 6, 1):
        price = round(price + 2.0, 2)       # price increase test
    return price


def return_rate_on(p: dict, d: date) -> float:
    r = p["return_rate"]
    if p["scenario"] == "high_returns" and d >= date(2026, 6, 1):
        r *= 1.55                          # new supplier batch
    return r


def fake_asin(rng) -> str:
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
    return "B0" + "".join(rng.choice(list(chars), 8))


def order_id(rng) -> str:
    return f"{rng.integers(111, 115)}-{rng.integers(1_000_000, 9_999_999)}-{rng.integers(1_000_000, 9_999_999)}"


RETURN_REASONS = {
    "default": (["UNWANTED_ITEM", "NOT_AS_DESCRIBED", "DEFECTIVE", "DAMAGED_BY_CARRIER", "ORDERED_WRONG_ITEM", "QUALITY_UNACCEPTABLE"],
                [.32, .16, .18, .10, .12, .12]),
    "NP-WB-32": (["DEFECTIVE", "QUALITY_UNACCEPTABLE", "UNWANTED_ITEM", "NOT_AS_DESCRIBED"], [.52, .22, .14, .12]),
    "LM-NH-M": (["APPAREL_TOO_SMALL", "APPAREL_TOO_LARGE", "UNWANTED_ITEM", "NOT_AS_DESCRIBED"], [.41, .27, .17, .15]),
}
RETURN_COMMENTS = {
    "NP-WB-32": ["Lid leaks in my bag", "Straw lid leaking after a week", "Leaks when tipped over", "Not as cold as expected"],
    "LM-NH-M": ["Too small for my lab", "Size chart is off", "Chest strap too tight", "Too big, slips off"],
}


PLACEMENTS = ["Top of Search", "Rest of Search", "Product Pages"]
NEG_THEMES = {
    "NP-WB-32": (["Lid leaks", "Not insulated enough", "Straw broke", "Arrived dented"], [.55, .2, .15, .1]),
    "LM-NH-M": (["Sizing runs small", "Sizing runs large", "Dog slips out", "Buckle broke"], [.45, .25, .18, .12]),
    "NP-KS-01": (["Dulls blades", "Hard to use", "Smaller than expected"], [.4, .35, .25]),
    "LM-SF-01": (["Too shallow", "Slides on floor", "Smaller than expected"], [.4, .35, .25]),
}
DEFAULT_THEMES = (["Arrived damaged", "Stopped working", "Smaller than expected", "Poor value for money"], [.3, .25, .25, .2])


def placements_for(p: dict, kw_daily: list, campaigns: list, rng) -> list:
    """Split each campaign's weekly totals across Sponsored Products placements.
    Top of Search converts best and costs most; Product Pages convert worst
    (much worse for the PPC-waste and loss-maker products). Totals reconcile
    exactly to the targeting report."""
    short = p["sku"].split("-", 1)[1]
    camp_ids = {c["campaign_id"]: c["campaign_name"].split(" | ")[-1] for c in campaigns if c["campaign_name"].split(" | ")[1] == short}
    df = pd.DataFrame([r for r in kw_daily if r["campaign_id"] in camp_ids])
    if df.empty:
        return []
    df["week_start"] = pd.to_datetime(df.date).dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")
    wk = df.groupby(["campaign_id", "week_start"], as_index=False)[["impressions", "clicks", "cost", "attributed_orders_7d", "attributed_sales_7d"]].sum()
    pp_conv = .45 if p["scenario"] in ("ppc_waste", "loss_maker") else .72
    rows = []
    for cid_, g in wk.groupby("campaign_id"):
        kind = camp_ids[cid_]
        base = {"Exact": [.46, .38, .16], "Broad": [.30, .45, .25], "Auto": [.18, .37, .45]}[kind]
        conv = np.array([1.45, .92, pp_conv])
        for r in g.itertuples():
            sh = np.array(base) * rng.uniform(.9, 1.1, 3); sh /= sh.sum()
            ssh = sh * conv; ssh /= ssh.sum()
            imp = np.floor(r.impressions * sh).astype(int); imp[-1] = r.impressions - imp[:-1].sum()
            clk = np.floor(r.clicks * sh).astype(int); clk[-1] = r.clicks - clk[:-1].sum()
            cost = np.round(r.cost * sh * np.array([1.12, .97, .9]) / (sh * np.array([1.12, .97, .9])).sum(), 2); cost[-1] = round(r.cost - cost[:-1].sum(), 2)
            orders = np.floor(r.attributed_orders_7d * ssh).astype(int); orders[-1] = r.attributed_orders_7d - orders[:-1].sum()
            sales = np.round(r.attributed_sales_7d * ssh, 2); sales[-1] = round(r.attributed_sales_7d - sales[:-1].sum(), 2)
            for k, pl in enumerate(PLACEMENTS):
                rows.append(dict(week_start=r.week_start, campaign_id=cid_, placement=pl, impressions=int(imp[k]), clicks=int(clk[k]),
                                 cost=float(cost[k]), attributed_orders_7d=int(orders[k]), attributed_sales_7d=float(sales[k])))
    return rows


def reviews_for(p: dict, traffic: list, rng) -> tuple[list, list]:
    """Weekly review counts and star ratings. Products with a quality problem
    (high returns) start collecting more 1-2 star reviews after June 2026."""
    t = pd.DataFrame([r for r in traffic if r["sku"] == p["sku"]])
    t["week_start"] = pd.to_datetime(t.date).dt.to_period("W-SUN").dt.start_time
    wk = t.groupby("week_start").units_ordered.sum()
    total_new = 0.025 * wk.sum()
    count, star_sum = max(int(p["reviews"] - total_new), 30), 0.0
    star_sum = count * p["rating"]
    rows, negs = [], []
    themes, probs = NEG_THEMES.get(p["sku"], DEFAULT_THEMES)
    for w, units in wk.items():
        n = int(rng.poisson(units * 0.025))
        neg_p = 0.07
        if p["scenario"] == "high_returns" and w >= pd.Timestamp("2026-06-01"):
            neg_p = 0.30
        if p["scenario"] == "weak_listing":
            neg_p = 0.11
        n_neg = int(rng.binomial(n, neg_p))
        stars = list(rng.choice([1, 2], n_neg, p=[.55, .45])) + list(rng.choice([3, 4, 5], n - n_neg, p=[.08, .27, .65]))
        count += n; star_sum += sum(stars)
        rows.append(dict(week_start=w.strftime("%Y-%m-%d"), sku=p["sku"], new_reviews=n, new_negative_reviews=n_neg,
                         avg_new_rating=round(float(np.mean(stars)), 2) if n else None, cumulative_reviews=count,
                         star_rating=round(star_sum / count, 2)))
        for s_ in stars[:n_neg]:
            negs.append(dict(review_date=(w + pd.Timedelta(days=int(rng.integers(0, 7)))).strftime("%Y-%m-%d"), sku=p["sku"],
                             stars=int(s_), theme=str(rng.choice(themes, p=probs))))
    return rows, negs


def generate_client(cid: str) -> None:
    cfg = CLIENTS[cid]
    rng = np.random.default_rng(cfg["seed"])
    rng2 = np.random.default_rng(cfg["seed"] + 1000)  # separate stream for v2 files, so v1 data stays identical
    out = OUT / cid
    out.mkdir(parents=True, exist_ok=True)
    products = PRODUCTS[cid]
    for p in products:
        p["asin"] = fake_asin(rng)

    orders, settle, returns, inv_rows, traffic = [], [], [], [], []
    kw_daily, st_rows, campaigns, ad_groups, targets = [], [], [], [], []
    ranks, comp_rows, placement_rows, review_rows, neg_review_rows = [], [], [], [], []
    settlement_of = lambda d: f"{cid[-1].upper()}{((d - START).days // 14):03d}"  # 14-day settlement cycles
    camp_seq, ag_seq, tgt_seq = 100000, 200000, 300000
    inbound_rows = []

    for p in products:
        sku, sc = p["sku"], p["scenario"]
        base_sessions = p["sessions"] * SESSION_SCALE
        expected_daily = base_sessions * p["cvr"]

        # ---------- advertising structure ----------
        bid = round(0.55 + p["price"] * 0.028, 2)
        if sc == "loss_maker":
            bid = round(bid * 1.15, 2)
        kws = sorted(p["keywords"], key=lambda k: -k[1] * k[2])
        camp_defs = [
            ("Auto", "auto", [("close-match", "TARGETING_EXPRESSION_PREDEFINED"), ("loose-match", "TARGETING_EXPRESSION_PREDEFINED"),
                              ("substitutes", "TARGETING_EXPRESSION_PREDEFINED"), ("complements", "TARGETING_EXPRESSION_PREDEFINED")]),
            ("Exact", "manual", [(k[0], "EXACT") for k in kws[:3]]),
            ("Broad", "manual", [(k[0], "BROAD") for k in kws[:4]]),
        ]
        ad_entities = []
        for cname, ttype, tlist in camp_defs:
            camp_seq += 1
            ag_seq += 1
            short = sku.split("-", 1)[1]
            budget = round(expected_daily * p["price"] * (0.10 if cname != "Exact" else 0.08), 0) + 5
            campaigns.append(dict(campaign_id=camp_seq, campaign_name=f"SP | {short} | {cname}", campaign_type="sponsoredProducts",
                                  targeting_type=ttype, daily_budget=budget, state="enabled", start_date=START.isoformat()))
            ad_groups.append(dict(ad_group_id=ag_seq, campaign_id=camp_seq, ad_group_name=f"{short} - {cname}", default_bid=bid, sku=sku, asin=p["asin"]))
            for text, mtype in tlist:
                tgt_seq += 1
                rel = next((k[2] for k in p["keywords"] if k[0] == text), 0.8)
                tbid = round(bid * (1.2 if mtype == "EXACT" else 0.9 if mtype == "BROAD" else 0.75), 2)
                targets.append(dict(target_id=tgt_seq, ad_group_id=ag_seq, campaign_id=camp_seq, keyword_text=text, match_type=mtype, bid=tbid, state="enabled"))
                waste = {"ppc_waste": .55, "loss_maker": .20}.get(sc, .09) if mtype != "EXACT" else 0.03
                if mtype == "TARGETING_EXPRESSION_PREDEFINED" and text in ("loose-match", "complements"):
                    waste += 0.12
                ad_entities.append(dict(campaign_id=camp_seq, ad_group_id=ag_seq, target_id=tgt_seq, text=text, mtype=mtype, bid=tbid,
                                        rel=rel, waste=min(waste, .7),
                                        ctr={"EXACT": .0060, "BROAD": .0038, "TARGETING_EXPRESSION_PREDEFINED": .0032}[mtype],
                                        cr_mult={"EXACT": 1.35, "BROAD": .85, "TARGETING_EXPRESSION_PREDEFINED": .8}[mtype] * rel ** 2,
                                        imp=base_sessions * {"EXACT": 9, "BROAD": 7, "TARGETING_EXPRESSION_PREDEFINED": 3.2}[mtype]
                                            * {"ppc_waste": 1.8, "loss_maker": 1.25}.get(sc, 1.0)))
        relevant_terms = [k for k in p["keywords"]]
        irrelevant = list(rng.choice(IRRELEVANT_TERMS[cid], 3, replace=False))
        if sku == "LM-CF-2L":
            irrelevant = ["dog water bowl", "fountain pump replacement", "automatic cat feeder"]

        # ---------- inventory policy ----------
        batches = [[START - timedelta(days=int(rng.integers(20, 80))), int(expected_daily * 85)]]  # FIFO [arrival, qty]
        pipeline = []  # [arrival_date, qty, ship_date]
        if sc == "overstock":
            pipeline.append([date(2026, 2, 2), int(expected_daily * 520), date(2026, 1, 10)])
        unsellable = 0
        week_st = {}

        for i, d in enumerate(DAYS):
            t = i / (len(DAYS) - 1)
            # arrivals
            for po in [po for po in pipeline if po[0] == d]:
                batches.append([d, po[1]])
                pipeline.remove(po)
            on_hand = sum(b[1] for b in batches)
            # weekly replenishment review
            freeze = (sc == "stockout_risk" and d >= (date(2026, 9, 14) if sku.startswith("NP") else date(2026, 8, 20))) or sc == "overstock"
            if d.weekday() == 0 and not freeze:
                demand_rate = expected_daily * p["growth"] ** t * 1.1
                position = on_hand + sum(po[1] for po in pipeline)
                if position < demand_rate * (LEAD_TIME + 40):
                    qty = int(round(demand_rate * 70 / 50.0) * 50) or 50
                    if sc == "stockout_risk" and d >= date(2026, 8, 25):
                        qty = int(qty * 0.55)  # supplier could only ship a partial order
                    pipeline.append([d + timedelta(days=LEAD_TIME), qty, d + timedelta(days=LEAD_TIME - 18)])
                    inbound_rows.append(dict(shipment_id=f"FBA{cid[-1].upper()}{rng.integers(10**7, 10**8)}", sku=sku, created_date=d.isoformat(),
                                             ship_date=(d + timedelta(days=LEAD_TIME - 18)).isoformat(),
                                             expected_arrival=(d + timedelta(days=LEAD_TIME)).isoformat(), quantity=qty))
                    settle.append(dict(settlement_id=settlement_of(d), posted_date=(d + timedelta(days=LEAD_TIME)).isoformat(), order_id=None, sku=sku,
                                       transaction_type="other-transaction", amount_type="FBA Inventory Reimbursement" if False else "Other",
                                       amount_description="Inbound Transportation Fee", quantity=qty, amount=round(-0.32 * qty, 2)))

            s_mult, c_mult = scenario_effects(p, d, t)
            price = price_on(p, d)
            sea = season(d, sc)
            sessions = rng.poisson(base_sessions * sea * s_mult)
            in_stock = on_hand > 0
            cvr = p["cvr"] * c_mult * (1.25 if d in EVENTS else 1.0)
            demand_units = rng.poisson(max(sessions * cvr, 0)) if in_stock else 0

            # ---------- ads (paused automatically when out of stock) ----------
            ad_units_total = 0
            for e in ad_entities:
                if not in_stock:
                    continue
                imps = rng.poisson(e["imp"] * sea * s_mult)
                clicks = rng.binomial(imps, e["ctr"] * (1.1 if d in EVENTS else 1.0))
                cpc = e["bid"] * rng.uniform(0.50, 0.78) * (1.25 if d in EVENTS or d.month in (11, 12) else 1.0)
                cost = round(clicks * cpc, 2)
                bad_clicks = rng.binomial(clicks, e["waste"])
                good_clicks = clicks - bad_clicks
                units = rng.binomial(good_clicks, min(p["cvr"] * c_mult * e["cr_mult"], 0.6))
                ad_units_total += units
                kw_daily.append(dict(date=d.isoformat(), campaign_id=e["campaign_id"], ad_group_id=e["ad_group_id"], target_id=e["target_id"],
                                     keyword_text=e["text"], match_type=e["mtype"], impressions=imps, clicks=clicks, cost=cost,
                                     attributed_units_7d=int(units), attributed_orders_7d=int(units - rng.binomial(units, .06)),
                                     attributed_sales_7d=round(units * price, 2), _bad=bad_clicks))
                # search term attribution (aggregated weekly)
                wk = (d - timedelta(days=d.weekday())).isoformat()
                if clicks:
                    cpc_eff = cost / clicks
                    # bad clicks -> irrelevant terms
                    if bad_clicks:
                        split = rng.multinomial(bad_clicks, [.55, .30, .15])
                        for term, c in zip(irrelevant, split):
                            if c:
                                key = (wk, e["target_id"], term)
                                r = week_st.setdefault(key, [0, 0, 0.0, 0, 0.0, e])
                                r[0] += c * 30; r[1] += c; r[2] += c * cpc_eff
                    if good_clicks:
                        if e["mtype"] == "EXACT":
                            pool = [(e["text"], 1.0)]
                        else:
                            pool = [(k[0], k[1] * k[2]) for k in relevant_terms]
                        w = np.array([x[1] for x in pool], dtype=float); w /= w.sum()
                        split = rng.multinomial(good_clicks, w)
                        usplit = rng.multinomial(units, w) if units else np.zeros(len(pool), int)
                        rel_of = {k[0]: k[2] for k in relevant_terms}
                        for (term, _), c, u in zip(pool, split, usplit):
                            if c or u:
                                # low-relevance terms convert worse -> shift units away
                                if rel_of.get(term, 1) < .7 and u:
                                    u = int(rng.binomial(u, .45))
                                key = (wk, e["target_id"], term)
                                r = week_st.setdefault(key, [0, 0, 0.0, 0, 0.0, e])
                                r[0] += c * int(rng.integers(120, 260)); r[1] += c; r[2] += c * cpc_eff; r[3] += u; r[4] += u * price
            units_total = min(max(demand_units, int(ad_units_total * 1.25)), on_hand) if in_stock else 0

            # ---------- orders + settlement + returns ----------
            remaining = units_total
            promo_rate = EVENT_DISCOUNT.get(d, 0.10 if sc == "loss_maker" else 0.0)
            shipped_units = 0
            while remaining > 0:
                q = min(int(rng.choice([1, 2, 3], p=[.86, .11, .03])), remaining)
                remaining -= q
                oid = order_id(rng)
                ts = pd.Timestamp(d) + pd.Timedelta(seconds=int(rng.integers(0, 86400)))
                status = "Cancelled" if rng.random() < 0.012 else "Shipped"
                coupon = promo_rate > 0 and (d in EVENTS or rng.random() < 0.35)
                disc = round(price * q * promo_rate, 2) if coupon else 0.0
                orders.append(dict(amazon_order_id=oid, purchase_date=ts.isoformat(), order_status=status, fulfillment_channel="Amazon",
                                   sales_channel="Amazon.com", sku=sku, asin=p["asin"], quantity=q, currency="USD",
                                   item_price=round(price * q, 2), item_promotion_discount=disc,
                                   ship_state=rng.choice(["CA", "TX", "FL", "NY", "WA", "IL", "PA", "OH", "GA", "NC", "AZ", "CO"])))
                if status != "Shipped":
                    continue
                shipped_units += q
                pdate = (d + timedelta(days=2)).isoformat()
                gross = round(price * q, 2)
                referral = round(max((gross - disc) * p["referral"], 0.30), 2)
                sid = settlement_of(d + timedelta(days=2))
                base = dict(settlement_id=sid, posted_date=pdate, order_id=oid, sku=sku, transaction_type="Order", quantity=q)
                settle.append({**base, "amount_type": "ItemPrice", "amount_description": "Principal", "amount": gross})
                if disc:
                    settle.append({**base, "amount_type": "Promotion", "amount_description": "Principal", "amount": -disc})
                settle.append({**base, "amount_type": "ItemFees", "amount_description": "Commission", "amount": -referral})
                settle.append({**base, "amount_type": "ItemFees", "amount_description": "FBAPerUnitFulfillmentFee", "amount": round(-p["fba_fee"] * q, 2)})
                if rng.random() < 1 - (1 - return_rate_on(p, d)) ** q:
                    rdate = d + timedelta(days=int(rng.integers(4, 32)))
                    if rdate <= END:
                        reasons, probs = RETURN_REASONS.get(sku, RETURN_REASONS["default"])
                        reason = rng.choice(reasons, p=probs)
                        sellable = reason in ("UNWANTED_ITEM", "ORDERED_WRONG_ITEM", "APPAREL_TOO_SMALL", "APPAREL_TOO_LARGE") and rng.random() < .8
                        comment = rng.choice(RETURN_COMMENTS[sku]) if sku in RETURN_COMMENTS and rng.random() < .5 else ""
                        returns.append(dict(return_date=rdate.isoformat(), order_id=oid, sku=sku, asin=p["asin"], quantity=1, reason=reason,
                                            detailed_disposition="SELLABLE" if sellable else ("DEFECTIVE" if reason in ("DEFECTIVE", "QUALITY_UNACCEPTABLE") else "CUSTOMER_DAMAGED"),
                                            status="Unit returned to inventory", customer_comments=comment))
                        ref_amt = round(price - (disc / q if disc else 0), 2)
                        ref_fee = round(referral / q, 2)
                        rb = dict(settlement_id=settlement_of(rdate), posted_date=rdate.isoformat(), order_id=oid, sku=sku, transaction_type="Refund", quantity=1)
                        settle.append({**rb, "amount_type": "ItemPrice", "amount_description": "Principal", "amount": -ref_amt})
                        settle.append({**rb, "amount_type": "ItemFees", "amount_description": "Commission", "amount": ref_fee})
                        settle.append({**rb, "amount_type": "ItemFees", "amount_description": "RefundCommission", "amount": -round(min(5.0, ref_fee * .2), 2)})
                        if sellable:
                            batches.append([rdate, 1])
                        else:
                            unsellable += 1

            # FIFO consumption
            need = shipped_units
            batches.sort(key=lambda b: b[0])
            for b in batches:
                take = min(b[1], need)
                b[1] -= take
                need -= take
                if need == 0:
                    break
            batches = [b for b in batches if b[1] > 0]
            on_hand = sum(b[1] for b in batches)
            ages = [(d - b[0]).days for b in batches]
            age_bucket = lambda lo, hi: sum(b[1] for b, a in zip(batches, ages) if lo <= a <= hi)
            if d.day == 1 and unsellable:
                unsellable = 0  # monthly removal order
            inv_rows.append(dict(snapshot_date=d.isoformat(), sku=sku, asin=p["asin"], your_price=price,
                                 afn_fulfillable_quantity=on_hand, afn_reserved_quantity=int(on_hand * .03),
                                 afn_inbound_shipped_quantity=sum(po[1] for po in pipeline if po[2] <= d),
                                 afn_inbound_working_quantity=sum(po[1] for po in pipeline if po[2] > d),
                                 afn_unsellable_quantity=unsellable,
                                 inv_age_0_to_90_days=age_bucket(0, 90), inv_age_91_to_180_days=age_bucket(91, 180),
                                 inv_age_181_to_365_days=age_bucket(181, 365), inv_age_365_plus_days=age_bucket(366, 10_000)))
            traffic.append(dict(date=d.isoformat(), child_asin=p["asin"], sku=sku, sessions=sessions,
                                page_views=int(sessions * rng.uniform(1.25, 1.5)),
                                buy_box_percentage=round(100.0 if in_stock else 0.0, 1) if sc != "declining_competitor" or d < date(2026, 9, 1) else round(rng.uniform(88, 97), 1),
                                units_ordered=units_total, ordered_product_sales=round(units_total * price, 2),
                                unit_session_percentage=round(100 * units_total / sessions, 2) if sessions else 0.0))

            # monthly storage + aged inventory surcharge (posted on the 7th for prior month)
            if d.day == 7:
                prior = [r for r in inv_rows[-40:] if r["sku"] == sku and r["snapshot_date"][:7] == (d.replace(day=1) - timedelta(days=1)).isoformat()[:7]]
                if prior:
                    avg_units = np.mean([r["afn_fulfillable_quantity"] for r in prior])
                    m = (d.replace(day=1) - timedelta(days=1)).month
                    rate = 2.40 if m in (10, 11, 12) else 0.78
                    settle.append(dict(settlement_id=settlement_of(d), posted_date=d.isoformat(), order_id=None, sku=sku, transaction_type="other-transaction",
                                       amount_type="Other", amount_description="Storage Fee", quantity=int(avg_units), amount=round(-avg_units * p["cube_ft"] * rate, 2)))
                    aged = prior[-1]["inv_age_181_to_365_days"] + prior[-1]["inv_age_365_plus_days"]
                    if aged:
                        settle.append(dict(settlement_id=settlement_of(d), posted_date=d.isoformat(), order_id=None, sku=sku, transaction_type="other-transaction",
                                           amount_type="Other", amount_description="AgedInventorySurcharge", quantity=int(aged), amount=round(-aged * p["cube_ft"] * 1.50, 2)))

        for (wk, tid, term), (imp, clk, cost, units, sales, e) in week_st.items():
            st_rows.append(dict(week_start=wk, campaign_id=e["campaign_id"], ad_group_id=e["ad_group_id"], target_id=tid, keyword_text=e["text"],
                                match_type=e["mtype"], customer_search_term=term, impressions=imp, clicks=clk, cost=round(cost, 2),
                                attributed_units_7d=units, attributed_orders_7d=units, attributed_sales_7d=round(sales, 2)))

        # ---------- weekly keyword ranks + competitor prices ----------
        comps = list(rng.choice(COMPETITOR_BRANDS[cid], 3, replace=False))
        comp_asins = [fake_asin(rng) for _ in comps]
        comp_base = [p["price"] * rng.uniform(.9, 1.15) for _ in comps]
        comp_rating = [round(float(rng2.uniform(4.1, 4.7)), 1) for _ in comps]
        comp_reviews0 = [int(rng2.integers(600, 7000)) for _ in comps]
        comp_review_growth = [int(rng2.integers(2, 12)) for _ in comps]
        base_rank = {k[0]: (int(rng.integers(2, 9)) if k[0] in p["in_listing"] else int(rng.integers(25, 70))) for k in p["keywords"]}
        for d in DAYS[::7]:
            t = (d - START).days / 365
            s_mult, c_mult = scenario_effects(p, d, t)
            for kw, vol, rel in p["keywords"]:
                listed = kw in p["in_listing"]
                indexed = listed or (rng.random() < .35)
                drift = 1.0
                if p["scenario"] in ("declining_rank", "declining_competitor"):
                    drift = 1 / max(s_mult * c_mult, .3) ** 1.4
                if p["scenario"] == "growth":
                    drift = 1 / (p["growth"] ** t)
                rank = int(max(1, base_rank[kw] * drift * rng.uniform(.85, 1.15))) if indexed else None
                ranks.append(dict(week_start=d.isoformat(), sku=sku, asin=p["asin"], keyword=kw,
                                  search_volume_monthly=int(vol * MONTH_FACTOR[d.month] * rng.uniform(.95, 1.05)),
                                  organic_rank=rank, sponsored_rank=int(rng.integers(1, 12)) if rel > .6 else None, is_indexed=indexed))
            wk_i = (d - START).days // 7
            for j, (brand, casin, cp) in enumerate(zip(comps, comp_asins, comp_base)):
                cprice = cp
                cut = date(2026, 9, 1) if sku.startswith("NP") else date(2026, 9, 15)
                aggressive = p["scenario"] == "declining_competitor" and j == 0 and d >= cut
                if aggressive:
                    cprice = p["price"] * 0.76
                jitter = rng.uniform(.97, 1.03)
                rng.uniform(4.0, 4.8); rng.integers(300, 9000)  # draws kept so the v1 random stream is unchanged
                bsr = int(rng.integers(800, 25000) * (0.4 if cprice < p["price"] * .8 else 1))
                extra = 1.5 * max((d - cut).days, 0) / 7 if aggressive else 0   # price cut -> faster review growth
                comp_rows.append(dict(week_start=d.isoformat(), sku=sku, our_asin=p["asin"], our_price=price_on(p, d), competitor_brand=brand,
                                      competitor_asin=casin, competitor_price=round(cprice * jitter, 2),
                                      competitor_rating=comp_rating[j], competitor_reviews=int(comp_reviews0[j] + comp_review_growth[j] * wk_i + extra * 8),
                                      competitor_bsr=bsr))

        # ---------- v2: placement split + customer reviews (separate random stream) ----------
        placement_rows.extend(placements_for(p, kw_daily, campaigns, rng2))
        r_rows, n_rows = reviews_for(p, traffic, rng2)
        review_rows.extend(r_rows); neg_review_rows.extend(n_rows)

    # ---------- product master + listings ----------
    prod_rows, list_rows, kwu_rows = [], [], []
    for p in products:
        prod_rows.append(dict(sku=p["sku"], asin=p["asin"], brand=cfg["brand"], product_name=p["title"].split(",")[0][:70], category=p["category"],
                              list_price=p["price"], unit_landed_cost=p["unit_cost"], fba_fee_per_unit=p["fba_fee"], referral_fee_pct=p["referral"],
                              cubic_feet=p["cube_ft"], lead_time_days=LEAD_TIME, launch_date=p.get("launch", "2024-03-01")))
        listed = p["in_listing"]
        title_kw = [k for k in listed if k in p["title"].lower()]
        bullet_kw = [k for k in listed if k not in title_kw][:3]
        backend_kw = [k for k in listed if k not in title_kw and k not in bullet_kw]
        n_bullets = 5 if p["images"] >= 5 else 3
        bullets = [f"{k.upper()}: built for everyday use, tested for durability and easy to clean." for k in bullet_kw]
        bullets += ["PREMIUM MATERIALS: food safe, durable and designed to last.", "GIFT READY: arrives in protective packaging.",
                    "WORRY FREE: 30 day hassle free returns and responsive support.", "EASY CARE: wipe clean in seconds."][: max(n_bullets - len(bullets), 0)]
        desc_len = 1600 if p["aplus"] else (180 if p["scenario"] == "weak_listing" else 650)
        list_rows.append(dict(sku=p["sku"], asin=p["asin"], title=p["title"], bullet_1=bullets[0] if len(bullets) > 0 else "",
                              bullet_2=bullets[1] if len(bullets) > 1 else "", bullet_3=bullets[2] if len(bullets) > 2 else "",
                              bullet_4=bullets[3] if len(bullets) > 3 else "", bullet_5=bullets[4] if len(bullets) > 4 else "",
                              description_length=desc_len, backend_search_terms=" ".join(backend_kw), image_count=p["images"],
                              has_video=p["video"], has_aplus_content=p["aplus"], star_rating=p["rating"], review_count=p["reviews"]))
        for kw, vol, rel in p["keywords"]:
            kwu_rows.append(dict(sku=p["sku"], keyword=kw, search_volume_monthly=vol, relevance_score=rel))

    def save(name, rows, drop=()):
        df = pd.DataFrame(rows).drop(columns=list(drop), errors="ignore")
        df.insert(0, "client_id", cid)
        df.to_csv(out / f"{name}.csv", index=False)
        return df

    save("products", prod_rows)
    save("listings", list_rows)
    save("keyword_universe", kwu_rows)
    save("orders", orders)
    save("settlement", settle)
    save("returns", returns)
    save("fba_inventory_daily", inv_rows)
    save("fba_inbound_shipments", inbound_rows)
    save("sales_traffic_daily", traffic)
    save("ads_campaigns", campaigns)
    save("ads_ad_groups", ad_groups)
    save("ads_targets", targets)
    save("ads_keyword_daily", kw_daily, drop=["_bad"])
    save("ads_search_terms_weekly", st_rows)
    save("keyword_ranks_weekly", ranks)
    save("competitor_prices_weekly", comp_rows)
    save("ads_placement_weekly", placement_rows)
    save("reviews_weekly", review_rows)
    save("negative_reviews", neg_review_rows)
    rev = sum(o["item_price"] for o in orders)
    print(f"{cid}: {len(orders):,} orders, ${rev:,.0f} gross sales, {len(settle):,} settlement rows, {len(kw_daily):,} ad rows")


def write_samples(n: int = 200) -> None:
    """Small committed samples so reviewers can see each raw report without running the generator."""
    for f in sorted(OUT.glob("client_*/*.csv")):
        dest = ROOT / "data" / "sample" / f.parent.name / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        pd.read_csv(f, nrows=n).to_csv(dest, index=False)


if __name__ == "__main__":
    for cid in CLIENTS:
        generate_client(cid)
    write_samples()
    (OUT / "README.md").write_text(
        "# Raw data (synthetic)\n\nGenerated by `data_generation/generate_data.py`. Every seller, brand, ASIN, order and "
        "competitor is fictional. Column names follow Amazon SP-API / Amazon Ads report conventions so the SQL layer can be "
        "pointed at real exports with minimal mapping.\n")
