"""Build review.html, a map page for marking the true building of each point.

Open the page in a browser, pick a point, click the building it really was
(or "Not mapped" / "Skip"), then "Download truth.csv" and save it next to
matched-points.geojson. Score it with ``building-matcher score``.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

from shapely.geometry import Polygon

from .matcher import load_buildings

NEAR_M = 80.0  # show buildings within this distance of a point


def build_review(results_dir: Path, buildings_path: Path, photos_dir: Path | None = None) -> Path:
    res = Path(results_dir)
    pts = json.loads((res / "matched-points.geojson").read_text(encoding="utf-8"))["features"]
    blds = []
    for bid, geom in load_buildings(buildings_path):
        poly = geom if isinstance(geom, Polygon) else max(geom.geoms, key=lambda g: g.area)
        c = poly.centroid
        for p in pts:
            lng, lat = p["geometry"]["coordinates"]
            dy = (c.y - lat) * 111320
            dx = (c.x - lng) * 111320 * math.cos(math.radians(lat))
            if math.hypot(dx, dy) < NEAR_M:
                blds.append({"id": bid, "ring": [[y, x] for x, y in poly.exterior.coords]})
                break
    rel = os.path.relpath(photos_dir, res) if photos_dir else ""
    html = (
        _TEMPLATE.replace("__PTS__", json.dumps(pts))
        .replace("__BLDS__", json.dumps(blds))
        .replace("__REL__", rel)
    )
    dest = res / "review.html"
    dest.write_text(html, encoding="utf-8")
    print(f"review.html: {len(pts)} points, {len(blds)} buildings shown")
    return dest


_TEMPLATE = """<!doctype html><html><head><meta charset=utf-8><title>Mark true buildings</title>
<link rel=stylesheet href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>body{margin:0;font:14px sans-serif;display:flex;height:100vh}#map{flex:1}
#side{width:380px;overflow:auto;padding:8px;box-sizing:border-box;border-left:1px solid #ccc}
.pt{border:1px solid #ddd;border-radius:4px;padding:6px;margin:4px 0;cursor:pointer}
.pt.sel{border-color:#d00;background:#fff4f4}.pt.done{background:#eef8ee}
.pt img{max-width:100%;margin-top:4px}button{margin:2px}.small{color:#666;font-size:12px}
.lbl{background:#fff;border:1px solid #333;padding:0 3px;font-weight:bold}</style></head><body>
<div id=map></div><div id=side>
<b>How to use</b><div class=small>Click a point in the list (or on the map). Its top-3 guesses are
outlined: 1 red, 2 orange, 3 yellow (blue = other OSM buildings). Click the building it really
was, or use the buttons. Then Download truth.csv into the results folder.</div>
<button onclick=dl()>Download truth.csv</button> <span id=count></span>
<div id=list></div></div>
<script>
const PTS=__PTS__, BLDS=__BLDS__, PHOTOS="__REL__", KEY="truth:"+location.pathname;
const truth=JSON.parse(localStorage.getItem(KEY)||'{}');
const map=L.map('map',{maxZoom:22});
L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{maxZoom:22,maxNativeZoom:18,attribution:'Imagery Esri; buildings OpenStreetMap'}).addTo(map);
let cur=null; const blayer={};
BLDS.forEach(b=>{const pl=L.polygon(b.ring,{color:'#36c',weight:1,fillOpacity:.15}).addTo(map);
 pl.on('click',()=>{if(cur){truth[cur]=b.id;save();}}); pl.bindTooltip(b.id); blayer[b.id]=pl;});
const pm={};
PTS.forEach(f=>{const p=f.properties,[lng,lat]=f.geometry.coordinates;
 const m=L.circleMarker([lat,lng],{radius:6,color:'#000',fillColor:'#f0f',fillOpacity:1}).addTo(map);
 m.bindTooltip(p.id,{permanent:true,direction:'right',className:'lbl'}); m.on('click',()=>sel(p.id)); pm[p.id]=m;
 L.circle([lat,lng],{radius:p.accuracy_used_m,color:'#f0f',weight:1,fill:false,dashArray:'3'}).addTo(map);});
map.fitBounds(L.featureGroup(Object.values(pm)).getBounds().pad(.1));
function style(){const f=PTS.find(x=>x.properties.id===cur);const cols=['#d00','#f80','#ec0'];
 BLDS.forEach(b=>blayer[b.id].setStyle({color:'#36c',weight:1,fillColor:'#36c',fillOpacity:.15}));
 if(!f)return; f.properties.candidates.forEach((c,i)=>blayer[c.building]&&blayer[c.building].setStyle({color:cols[i],weight:3}));
 const t=truth[cur]; if(t&&blayer[t])blayer[t].setStyle({fillColor:'#0a0',fillOpacity:.6});}
function sel(id){cur=id;const [lng,lat]=PTS.find(x=>x.properties.id===id).geometry.coordinates;map.setView([lat,lng],20);render();}
function esc(t){return String(t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function save(){localStorage.setItem(KEY,JSON.stringify(truth));render();}
function setT(id,v){truth[id]=v;save();}
function render(){style();const L_=document.getElementById('list');L_.innerHTML='';
 PTS.forEach(f=>{const p=f.properties,d=document.createElement('div');
  d.className='pt'+(p.id===cur?' sel':'')+(truth[p.id]?' done':'');
  const c=p.candidates.map((c,i)=>(i+1)+'. '+c.building.replace('osm:way/','')+' '+Math.round(c.probability*100)+'%').join('<br>');
  d.innerHTML='<b>'+p.id+'</b> acc '+p.accuracy_used_m+' m'+(p.accuracy_assumed?' (assumed)':'')+'<br>'+(p.message?esc(p.message):'<i>no text</i>')+
   '<div class=small>'+c+'</div><div>True: <b>'+(truth[p.id]||'-')+'</b></div>'+
   (p.id===cur?'<button onclick="setT(\\''+p.id+'\\',\\'not_mapped\\')">Not mapped</button><button onclick="setT(\\''+p.id+'\\',\\'skip\\')">Skip / unsure</button><button onclick="delete truth[\\''+p.id+'\\'];save()">Clear</button>':'')+
   (p.photos||[]).map(x=>'<img src="'+PHOTOS+'/'+encodeURIComponent(x)+'">').join('');
  d.onclick=e=>{if(e.target.tagName!=='BUTTON'&&p.id!==cur)sel(p.id)};L_.appendChild(d);});
 document.getElementById('count').textContent=Object.keys(truth).length+'/'+PTS.length+' marked';}
function dl(){const rows=['point_id,true_building'].concat(PTS.map(f=>f.properties.id+','+(truth[f.properties.id]||'')));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.join('\\n')+'\\n'],{type:'text/csv'}));a.download='truth.csv';a.click();}
render();
</script></body></html>"""
