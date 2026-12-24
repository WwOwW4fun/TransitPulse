'use client';
import {useEffect,useRef} from 'react';
import maplibregl from 'maplibre-gl';
import geo from './geography.json';
export default function MapView({stop,position,direction}) {
  const host=useRef(null), map=useRef(null);
  useEffect(()=>{
    const m=new maplibregl.Map({container:host.current,center:[-71.097,42.356],zoom:11.6,style:{version:8,sources:{
      osm:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'},
      route:{type:'geojson',data:{type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:geo.lines}}}
    },layers:[{id:'paper',type:'background',paint:{'background-color':'#e8eee6'}},{id:'streets',type:'raster',source:'osm',paint:{'raster-saturation':-.8,'raster-opacity':.75}},{id:'route',type:'line',source:'route',paint:{'line-color':'#007761','line-width':4}}]}});
    map.current=m;m.addControl(new maplibregl.NavigationControl({showCompass:false}));
    return ()=>{map.current=null;m.remove()};
  },[]);
  useEffect(()=>{
    const m=map.current;if(!m)return;
    const markers=[];
    function mark(coords,color,title,isBus=false){
      const el=document.createElement(isBus?'img':'span');
      if(isBus){el.src='/bus.svg';el.alt=title;el.width=32;el.height=38;}
      else {el.className='pin';el.style.background=color;}
      el.title=title;
      markers.push(new maplibregl.Marker({element:el}).setLngLat(coords).addTo(m));
    }
    if(stop)mark(stop.coords,'#172d25',stop.name);
    const bus=position&&[position.longitude,position.latitude];
    if(bus)mark(bus,null,'Recorded bus',true);
    if(bus&&stop)m.fitBounds(new maplibregl.LngLatBounds(bus,bus).extend(stop.coords),{padding:65,maxZoom:15,duration:0});
    else if(stop)m.jumpTo({center:stop.coords,zoom:14});
    return ()=>markers.forEach(x=>x.remove());
  },[stop,position,direction]);
  return <div ref={host} className="map" aria-label="Route 1 replay map"/>;
}
