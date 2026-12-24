'use client';
import {useEffect,useState} from 'react';
export function useApi(path) {
  const [state,set]=useState({});
  useEffect(()=>{
    if(!path)return;
    const controller=new AbortController();
    fetch('/api'+path,{signal:controller.signal,cache:'no-store'}).then(async r=>{
      if(!r.ok)throw Error();
      const value=await r.json();
      if(!controller.signal.aborted)set({path,value});
    }).catch(()=>{if(!controller.signal.aborted)set({path,error:true})});
    return ()=>controller.abort();
  },[path]);
  return state.path===path?state:{};
}
export function stamp(time){
  return new Date(time).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
}
