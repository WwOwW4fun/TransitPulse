'use client';
import {useState} from 'react';
import dynamic from 'next/dynamic';
import geography from './geography.json';
import {useApi,stamp} from './shared';
const MapView=dynamic(()=>import('./map'),{ssr:false});
export default function Rider(){
  const {value,error}=useApi('/replay/decisions');
  const [dir,D]=useState('0'),[stop,S]=useState(''),[id,I]=useState('');
  const rows=(value?.decisions||[]).filter(r=>String(r.target[2])===dir);
  const stops=[...new Set([...rows.map(r=>r.target[4]),...geography.stops.filter(s=>s.directions.includes(dir)).map(s=>s.id)])];
  const name=k=>geography.stops.find(s=>s.id===k)?.name||'Stop '+k;
  const selected=stop||stops[0], candidates=rows.filter(r=>r.target[4]===selected);
  const row=candidates.find(r=>r.id===id)||candidates[0];
  const eta=useApi(row?'/eta?'+new URLSearchParams({route_id:'1',trip_id:row.target[1],stop_id:selected,prediction_id:row.id}):null);
  const audit=useApi(row?'/predictions/'+encodeURIComponent(row.id)+'/audit':null);
  return <><small>MBTA · TIMETABLE REPLAY</small><h1>Route 1</h1><div className="grid"><section><h2>Recorded journey</h2><label>Direction<select value={dir} onChange={e=>{D(e.target.value);S('');I('')}}><option value="0">0 · Harvard Square</option><option value="1">1 · Nubian Station</option></select></label><label>Target stop<select value={selected||''} onChange={e=>{S(e.target.value);I('')}}>{stops.map(k=><option key={k} value={k}>{name(k)}</option>)}</select></label><label>Recorded bus<select disabled={!row} value={row?.id||''} onChange={e=>I(e.target.value)}>{candidates.map(r=><option key={r.id} value={r.id}>{r.target[5]} · {stamp(r.predicted_at)}</option>)}</select></label><hr/><small>TIMETABLE ETA AT DECISION</small><h2 className="big">{eta.value?.status==='prediction_available'?Math.round(eta.value.predicted_eta_seconds)+' s':!row||eta.error||eta.value?'Unavailable':'Loading…'}</h2>{eta.value?.status==='prediction_available'&&<p>Vehicle observation age · {Math.round(eta.value.input_freshness_seconds)} s</p>}<p>Prediction interval unavailable</p>{error&&<p role="alert">Replay database unavailable</p>}</section><section className="mapbox"><MapView stop={geography.stops.find(s=>s.id===selected)} position={row?.position} direction={dir}/><footer>Bus icon · recorded position　 Dark · target stop　 Line · Route 1</footer></section></div>{audit.value&&<section><h2>Arrival history</h2>{audit.value.history.map(h=><p key={h.as_of}>{stamp(h.as_of)}　<strong>{h.status}</strong></p>)}</section>}</>;
}
