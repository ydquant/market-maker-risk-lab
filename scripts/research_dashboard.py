"""Build an offline study dashboard from unchanged recorded results."""

import argparse
import json
from pathlib import Path

from mmrl.artifacts import read_json

PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Market Maker Risk Lab | Research</title>
<style>
body{margin:0;background:#111820;color:#e8edf2;font:15px system-ui}main{max-width:1180px;
margin:auto;padding:28px}h1{font-size:30px}h2{font-size:21px;margin-top:32px}
p{color:#bac6d0;line-height:1.6}select,button{padding:10px;background:#243240;color:white;
border:1px solid #71808e;border-radius:4px}label{margin-right:12px}.cards{display:flex;
flex-wrap:wrap;gap:12px}.card{background:#1b2632;padding:16px;flex:1;min-width:170px}
strong{display:block;font-size:23px;margin-top:6px}canvas{width:100%;height:280px;
background:#1b2632;margin-top:12px}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:9px;border-bottom:1px solid #354350;text-align:right}th:first-child,
td:first-child{text-align:left}.scroll{overflow:auto;max-height:420px}a{color:#e0a177}
code{overflow-wrap:anywhere}button{cursor:pointer}section[hidden]{display:none}
</style><main><h1>Market Maker Risk Lab</h1>
<p>Synthetic research · <span id="version"></span> · account money in cents ·
all recorded evaluation seeds retained.
These short sessions do not establish live profitability or daily tail safety.</p>
<nav id="navigation"></nav>
<section id="overview"><h2>Study comparisons</h2><label for="study">Study</label>
<select id="study"></select><div id="cards" class="cards"></div>
<canvas id="episodes" width="1100" height="280" aria-label="Paired episode P&L"></canvas>
<p>Blue: baseline. Orange: candidate. Each point is one whole episode, in cohort order.
Bootstrap intervals are exploratory; participation is not matched automatically.</p>
<div class="scroll"><table id="rows"></table></div></section>
<section id="components" hidden><h2>P&L attribution</h2>
<p>For the selected study: holding + maker/hedge/exit edge − fees − net financing
− block impact = cash P&L.
Values are episode means in cents. Marked residuals are still inventory, not realised exits.</p>
<div class="scroll"><table id="parts"></table></div></section>
<section id="service" hidden><h2>Liquidity and outstanding risk</h2>
<p>The selected study reports participation, inventory-time, peak inventory and residuals.
A lower loss with much less activity does not establish a better market maker.</p>
<div class="scroll"><table id="activity"></table></div>
<h2>P03: same final hedge</h2><div class="scroll"><table id="sharedHedge"></table></div>
<p>For event-by-event books, quotes, fills and inventory, restore a row with
<code>scripts/replay_study.py</code>, then run <code>mmrl dashboard</code>.</p></section>
<section id="forecasts" hidden><h2>Independent forecast validation</h2>
<p id="forecastDescription"></p><canvas id="reliability" width="1100" height="280"
aria-label="Predicted versus observed fill probabilities"></canvas>
<p>Points: reliability bins, x = predicted probability, y = observed fill frequency.
The grey diagonal is perfect calibration. Counts and errors are recorded without refitting.</p>
<div class="scroll"><table id="calibration"></table></div></section>
<section id="regimes" hidden><h2>Full regime matrix</h2>
<p>Competitive unit quotes versus fitted finite-action quoting on the same complete cohort.
Stress outcomes are retained, including incomplete unwinds.</p>
<div class="scroll"><table id="regimeTable"></table></div></section>
<section id="audit" hidden><h2>Economic mechanisms</h2><p id="auditDescription"></p>
<div class="scroll"><table id="auditTable"></table></div>
<h2>Selected control interactions</h2>
<div class="scroll"><table id="interactionTable"></table></div>
<p>Interaction = Y11 − Y10 − Y01 + Y00. All four cells are in the source JSON.</p></section>
<p>Frozen package Python-source SHA-256: <code id="source"></code>.</p>
<p><a href="https://github.com/ydquant/market-maker-risk-lab">
Repository and model assumptions</a>.</p>
</main><script>
const data = __PAYLOAD__;
const $ = id => document.getElementById(id);
$('version').textContent='v'+data.provenance.version;
const avg = rows => rows.reduce((a,b)=>a+b,0)/rows.length;
const fmt = value => typeof value === 'number' ? value.toFixed(3) : String(value);
function table(id, headings, rows) {
  const target=$(id); target.replaceChildren();
  const header=document.createElement('tr');
  for(const name of headings){const cell=document.createElement('th');cell.textContent=name;
    header.append(cell);} target.append(header);
  for(const row of rows){const line=document.createElement('tr');
    for(const value of row){const cell=document.createElement('td');cell.textContent=fmt(value);
      line.append(cell);} target.append(line);}
}
function chart(id, series, probability=false) {
  const canvas=$(id), ctx=canvas.getContext('2d'), w=canvas.width, h=canvas.height;
  ctx.clearRect(0,0,w,h); const points=series.flatMap(s=>s.values);
  let ymin=probability?0:Math.min(0,...points.map(p=>p[1]));
  let ymax=probability?1:Math.max(1,...points.map(p=>p[1]));
  const xmax=probability?1:Math.max(1,...points.map(p=>p[0]));
  const x=v=>65+v/xmax*(w-90), y=v=>h-32-(v-ymin)/(ymax-ymin)*(h-55);
  ctx.strokeStyle='#7b8791';ctx.beginPath();ctx.moveTo(x(0),y(0));ctx.lineTo(w-20,y(0));
  if(probability){ctx.moveTo(x(0),y(0));ctx.lineTo(x(1),y(1));}ctx.stroke();
  ctx.fillStyle='#c2ccd5';ctx.fillText(ymin.toFixed(2),3,h-28);
  ctx.fillText(ymax.toFixed(2),3,18);
  for(const seriesItem of series){ctx.strokeStyle=seriesItem.colour;ctx.fillStyle=seriesItem.colour;
    ctx.beginPath();seriesItem.values.forEach(([a,b],i)=>{if(i===0)ctx.moveTo(x(a),y(b));
      else ctx.lineTo(x(a),y(b));});ctx.stroke();
    for(const [a,b] of seriesItem.values){
      ctx.beginPath();ctx.arc(x(a),y(b),2.8,0,Math.PI*2);ctx.fill();}}
}
const sections=['overview','components','service','forecasts','regimes','audit'];
for(const name of sections){const button=document.createElement('button');
  button.textContent=name[0].toUpperCase()+name.slice(1);
  button.onclick=()=>{for(const section of sections)$(section).hidden=section!==name;};
  $('navigation').append(button);}
for(const name of Object.keys(data.studies)){const option=document.createElement('option');
  option.value=name;option.textContent=name.toUpperCase();$('study').append(option);}
function update(){
  const study=data.studies[$('study').value];
  const a=study.rows.baseline, b=study.rows.candidate;
  $('cards').replaceChildren();
  for(const [name,value] of [['Baseline mean',avg(a.map(r=>r.net_pnl_cents))],
    ['Candidate mean',avg(b.map(r=>r.net_pnl_cents))],
    ['Paired difference',study.mean_difference_cents]]){
    const card=document.createElement('div');card.className='card';card.textContent=name+' (cents)';
    const strong=document.createElement('strong');strong.textContent=fmt(value);card.append(strong);
    $('cards').append(card);}
  const interval=document.createElement('p');interval.textContent='Paired 95% interval: ['+
    study.paired_95_interval_cents.map(fmt).join(', ')+'] cents.';$('cards').append(interval);
  chart('episodes',[{colour:'#7badcb',values:a.map((r,i)=>[i,r.net_pnl_cents])},
    {colour:'#e29258',values:b.map((r,i)=>[i,r.net_pnl_cents])}]);
  table('rows',['Seed','Baseline cents','Candidate cents','Difference cents'],
    a.map((r,i)=>[r.seed,r.net_pnl_cents,b[i].net_pnl_cents,b[i].net_pnl_cents-r.net_pnl_cents]));
  const monetary=['holding_pnl_cents','maker_edge_cents','hedge_edge_cents','exit_edge_cents',
    'fees_cents','financing_cost_cents','impact_cost_cents','net_pnl_cents',
    'accrual_remainder_cents','capital_opportunity_cost_cents','economic_pnl_cents'];
  const service=['filled_units','messages','inventory_unit_seconds','peak_inventory',
    'quoted_notional_cent_seconds','residual_inventory','research_rejections','hedged_units',
    'two_sided_service_fraction','obligation_breached','capital_cent_seconds'];
  const available=keys=>keys.filter(key=>[...a,...b].every(r=>Object.hasOwn(r,key)));
  table('parts',['Metric','Baseline mean','Candidate mean'],available(monetary).map(key=>
    [key,avg(a.map(r=>r[key])),avg(b.map(r=>r[key]))]));
  table('activity',['Metric','Baseline mean','Candidate mean'],available(service).map(key=>
    [key,avg(a.map(r=>r[key])),avg(b.map(r=>r[key]))]));
}
$('study').onchange=update;
const f=data.forecast_validation;
$('forecastDescription').textContent='Independent jump-family probes: '+f.orders+
  ' orders. Brier '+fmt(f.brier)+'. Conditional markout MAE '+fmt(f.markout_mae_ticks)+
  ' ticks; latency MAE '+fmt(f.latency_mae_ms)+
  ' ms; hedge cost MAE '+fmt(f.hedge_cost_mae_ticks)+' ticks.';
chart('reliability',[{colour:'#e29258',values:f.reliability.map(r=>[r.predicted,r.observed])}],true);
table('calibration',['Predicted','Observed','Count'],f.reliability.map(r=>[r.predicted,r.observed,r.count]));
table('regimeTable',
 ['Regime','Competitive cents','Fitted cents','Difference cents','Fitted residual'],
 Object.entries(data.regime_matrix).map(([name,s])=>[name,
 avg(s.rows.baseline.map(r=>r.net_pnl_cents)),avg(s.rows.candidate.map(r=>r.net_pnl_cents)),
 s.mean_difference_cents,avg(s.rows.candidate.map(r=>r.residual_inventory))]));
table('interactionTable',['Controls','Interaction cents','95% low','95% high'],
 Object.entries(data.interactions).map(([name,r])=>[name,r.mean_interaction_cents,...r.paired_95_interval]));
table('sharedHedge',['Policy','External units','Fees cents'],
 Object.entries(data.shared_hedge).map(([name,r])=>[name,r.volume,r.fees_cents]));
$('source').textContent=data.provenance.package_source_sha256;
$('auditDescription').textContent=data.audit ?
 'Exact Shapley effects over all friction combinations; '+
 'negative contributions reduce profit in this world. '+
 'Hold-without-exit cells carry marked residuals.' :
 'Supply --audit with the economic audit JSON to include attribution.';
table('auditTable',['Mechanism','Effect cents','95% low','95% high'],
 data.audit ? data.audit.shapley_effects.map(
 r=>[r.factor,r.pnl_effect_cents,...r.paired_95_interval]):[]);
update();
</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new dashboard output.")
    report = read_json(args.input)
    payload = {
        key: report[key]
        for key in ["provenance", "forecast_validation", "regime_matrix", "interactions"]
    }
    payload["studies"] = {
        key: {k: v for k, v in value.items() if k != "models"}
        for key, value in report["studies"].items()
        if "rows" in value
    }
    for nested in [payload["regime_matrix"], payload["interactions"]]:
        for value in nested.values():
            value.pop("models", None)
            for cell in value.get("cells", []):
                cell.pop("models", None)
    for coupling in ["coupled", "shifted_coupling"]:
        value = report["studies"]["r02"][coupling]
        payload["studies"]["r02-" + coupling] = {k: v for k, v in value.items() if k != "models"}
    payload["shared_hedge"] = report["studies"]["p03"]["results"]
    audit = None if args.audit is None else read_json(args.audit)
    if (
        audit
        and audit["provenance"]["package_source_sha256"]
        != report["provenance"]["package_source_sha256"]
    ):
        parser.error("The audit and research use different source fingerprints.")
    payload["audit"] = None if audit is None else {"shapley_effects": audit["shapley_effects"]}
    encoded = json.dumps(payload, allow_nan=False).replace("<", "\\u003c").replace("&", "\\u0026")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(PAGE.replace("__PAYLOAD__", encoded))
    print(args.output)


if __name__ == "__main__":
    main()
