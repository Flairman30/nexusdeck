/* SPDX-License-Identifier: GPL-3.0-or-later. Decky legacy plugin factory. */
(function(serverAPI) {
  "use strict";
  const R=window.SP_REACT, ui=window.DFL||window.DeckyFrontendLib||{}, h=R.createElement;
  const tint="#72d6bd", titleStyle={fontWeight:700,color:tint};
  const Button=ui.ButtonItem||function({children,onClick,disabled}){return h("button",{onClick,disabled,style:{width:"100%",padding:10,margin:"4px 0",color:"white",background:"#293644",border:"1px solid #46596a",borderRadius:5}},children);};
  const Section=ui.PanelSection||function({title,children}){return h("section",{style:{margin:"12px 0"}},h("h4",null,title),children);};
  const Row=ui.PanelSectionRow||function({children}){return h("div",{style:{marginBottom:6}},children);};
  const hint=(text)=>h(Row,null,h("div",{style:{fontSize:12,color:"#c4d4df",overflowWrap:"anywhere"}},text));
  const call=async(method,args={})=>{const r=await serverAPI.callPluginMethod(method,args);if(!r.success)throw new Error(typeof r.result==="string"?r.result:"Error de Decky");return r.result;};
  // Reference DS4 volume scale 0..79, displayed as percentages.
  const toRaw=(pct)=>Math.round(pct*79/100);
  const toPercent=(raw)=>Math.round(raw*100/79);
  const modes={auto:"Control del juego",manual:"Personalizado",battery:"Según batería"};
  function Content(){
    const [data,setData]=R.useState({devices:[],active:false,message:"Buscando mandos…",audio_volume:18});
    const [selected,setSelected]=R.useState("");
    const [speakerVolume,setSpeakerVolume]=R.useState(23);
    const [headphoneVolume,setHeadphoneVolume]=R.useState(10);
    const [advanced,setAdvanced]=R.useState(false);
    const [bridgeOpen,setBridgeOpen]=R.useState(false);
    const [ledOpen,setLedOpen]=R.useState(false);
    const [effectsOpen,setEffectsOpen]=R.useState(false);
    const initialized=R.useRef(false);
    const refreshing=R.useRef(false);
    const volumeQueue=R.useRef(Promise.resolve());
    const volumeTimers=R.useRef({});
    const sliderBusyUntil=R.useRef({speaker:0,headphones:0});
    const lastHpVol=R.useRef(null);
    const [strength,setStrength]=R.useState(35);
    const [rgb,setRGB]=R.useState([25,110,240]);
    const [brightness,setBrightness]=R.useState(100);
    const [sources,setSources]=R.useState([]);
    const [source,setSource]=R.useState("@DEFAULT_MONITOR@");
    const [compat,setCompat]=R.useState(false);
    const [busy,setBusy]=R.useState(false);
    const [message,setMessage]=R.useState("");
    const [backendError,setBackendError]=R.useState("");
    const [loaded,setLoaded]=R.useState(false);
    const [repoText,setRepoText]=R.useState("");
    const [repoOpen,setRepoOpen]=R.useState(false);
    const [updateBusy,setUpdateBusy]=R.useState(false);
    const [updateMessage,setUpdateMessage]=R.useState("");
    const refresh=async()=>{if(refreshing.current)return;refreshing.current=true;try{
      const d=await call("status");if(!Array.isArray(d?.devices))throw new Error("Respuesta de detección inválida");setData(d);setLoaded(true);setBackendError("");
      const now=Date.now();
      const spPct=toPercent(d.route_volumes?.speaker??18);
      const hpPct=toPercent(d.route_volumes?.headphones??8);
      if(!initialized.current){
        initialized.current=true;lastHpVol.current=hpPct;
        setSpeakerVolume(spPct);setHeadphoneVolume(hpPct);setSource(d.policy_source||"@DEFAULT_MONITOR@");setCompat(!!d.policy_compat);setRepoText(d.updates?.repository||"");
      }else{
        if(now>sliderBusyUntil.current.speaker)setSpeakerVolume(spPct);
        if(now>sliderBusyUntil.current.headphones){
          if(lastHpVol.current!==null&&lastHpVol.current!==hpPct){
            try{serverAPI.toaster?.toast?.({title:"Nexus Deck",body:"🎧 Audífonos: "+hpPct+"%",duration:1800});}catch(_){}
          }
          lastHpVol.current=hpPct;
          setHeadphoneVolume(hpPct);
        }
      }
      setSelected(old=>d.devices.some(x=>x.id===old)?old:(d.policy_device||d.devices[0]?.id||""));
    }catch(e){setBackendError(String(e));}finally{refreshing.current=false;}};
    R.useEffect(()=>{refresh();const timer=setInterval(refresh,1000);return()=>clearInterval(timer);},[]);
    const device=data.devices.find(x=>x.id===selected);
    const mode=device?.led?.mode||"auto";
    R.useEffect(()=>{if(device?.led){setRGB(device.led.rgb);setBrightness(device.led.brightness);}},[device?.key]);
    const run=async(method,args={})=>{
      setBusy(true);
      try{
        const res=await call(method,args);
        setMessage((method==="start_audio"||method==="configure_audio")&&res.ok?"":res.message||"");
        await refresh();
      }catch(e){setMessage(String(e));}
      finally{setBusy(false);}
    };
    const refreshSources=async()=>{setBusy(true);try{const r=await call("list_audio_sources");setSources(r.sources);setSource(old=>old==="@DEFAULT_MONITOR@"||r.sources.includes(old)?old:"@DEFAULT_MONITOR@");setMessage(r.message);}catch(e){setMessage(String(e));}finally{setBusy(false);}};
    const bridge=data.bridge||{mode:"native",active:false,descriptor:false,message:"",sink:null};
    const bridgeRequested=bridge.mode==="bridge";
    const activeHere=data.active&&data.audio_device===selected;
    const enabled=!backendError&&!!device&&device.writable&&!busy&&!activeHere&&!bridge.active;
    const sense=device&&(device.pid===0xce6||device.pid===0x0df2);
    const speaker=!!device?.speaker;
    const button=(text,fn,off=false,key=text)=>h(Row,{key},h(Button,{layout:"below",onClick:fn,disabled:off},text));
    const slider=(label,value,onChange,min,max,disabled=false,step=1)=>h(Row,{key:label},ui.SliderField?h(ui.SliderField,{label,value,min,max,step,showValue:true,onChange,disabled}):h("label",null,label+" "+value,h("input",{type:"range",min,max,value,step,disabled,onChange:e=>onChange(Number(e.target.value)),style:{width:"100%"}})));
    const apply=(m,color=rgb,b=brightness)=>run("set_led",{device:selected,mode:m,rgb:color,brightness:b});
    const effect=(action)=>run("effect",{device:selected,action,value:strength});
    const configure=(args)=>run("configure_audio",args);
    const selectDevice=(d)=>{setSelected(d.id);if(d.speaker)configure({device:d.id});};
    const chooseSource=(s)=>{setSource(s);configure({source:s});};
    const changeVolume=(which,v)=>{
      v=Math.round(v);
      sliderBusyUntil.current[which]=Date.now()+1200;
      if(which==="headphones")lastHpVol.current=v;
      (which==="speaker"?setSpeakerVolume:setHeadphoneVolume)(v);
      const send=()=>{
        volumeQueue.current=volumeQueue.current.catch(()=>{}).then(async()=>{
          try{const res=await call("set_audio_volume",{route:which,volume:toRaw(v)});if(!res.ok)setMessage(res.message);}
          catch(e){setMessage(String(e));}
        });
      };
      if(typeof setTimeout==="function"){
        if(volumeTimers.current[which])clearTimeout(volumeTimers.current[which]);
        volumeTimers.current[which]=setTimeout(send,100);
      }else{send();}
    };
    const toggle=(label,value,onChange,disabled=false)=>h(Row,{key:label},ui.ToggleField?
      h(ui.ToggleField,{label,checked:!!value,onChange,disabled}):
      h(Button,{layout:"below",onClick:()=>onChange(!value),disabled},label+" · "+(value?"Activado":"Desactivado")));
    const testTone=(r)=>run("start_audio",{device:selected,volume:toRaw(r==="headphones"?headphoneVolume:speakerVolume),live:false,source,compatibility:compat,route:r});
    const policyHere=data.policy_device===selected||(!data.policy_device&&speaker);
    const jackLabel=data.jack_connected===true?"Audífonos conectados":data.jack_connected===false?"Sin audífonos":"Esperando estado del jack";
    const audioLabel=activeHere?(data.audio_route==="headphones"?"Audífonos activos":"Parlante activo"):(data.auto_jack&&speaker?"Audio en espera":"Audio desactivado");
    const updates=data.updates||{current:"0.3.8",state:"unconfigured",repository:"",message:"Configura el repositorio público de GitHub."};
    const updateAction=async(method,args={})=>{
      setUpdateBusy(true);setUpdateMessage("");
      try{
        const res=await call(method,args);
        if(!res.ok)setUpdateMessage(res.message||"No se pudo buscar.");
        if(res.repository)setRepoText(res.repository);
        if(method==="configure_updates"&&res.repository)setRepoOpen(false);
        await refresh();
      }catch(e){setUpdateMessage(String(e));}
      finally{setUpdateBusy(false);}
    };
    const openRelease=()=>{
      const url=updates.release_url;
      if(!url||!/^https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/releases\/tag\/v?\d+\.\d+\.\d+$/.test(url))return;
      try{
        if(window.SteamClient?.System?.OpenInYourBrowser){window.SteamClient.System.OpenInYourBrowser(url);}
        else if(!window.open?.(url,"_blank","noopener,noreferrer"))setUpdateMessage("Abre esta dirección en el navegador: "+url);
      }catch(e){setUpdateMessage("Abre esta dirección en el navegador: "+url);}
    };
    const battery=device?.battery;
    const color=battery==null?"#8192a4":battery<=20?"#ff7777":battery<=50?"#eeb65a":"#6ad99a";
    const swatch="rgb("+rgb.map(c=>Math.round(c*brightness/100)).join(",")+")";
    return h("div",null,
      h(Section,{title:"Nexus Deck · "+updates.current},
        h(Row,null,h("div",{style:{borderRadius:8,padding:12,background:"#1a2f39"}},
          h("div",{style:titleStyle},backendError?"Error de conexión con el plugin":!loaded?"Detectando mandos…":device?device.name:"Sin mando conectado"),
          h("div",{style:{fontSize:12,marginTop:5,color:"#c8d5de"}},backendError?backendError:!loaded?"Esperando respuesta de Decky.":device?device.transport+" · "+(device.writable?"HID disponible":"Sin permiso HID"):"Conecta un mando PlayStation desde SteamOS."),
          device&&h("div",{style:{color,fontWeight:700,marginTop:8}},battery==null?"Batería no disponible":battery+"% · "+(device.charging==="Charging"?"Cargando":"Batería")),
          device&&battery!=null&&h("div",{style:{height:5,background:"#38495a",borderRadius:4,marginTop:5}},h("div",{style:{height:5,width:battery+"%",background:color,borderRadius:4}}))
        )),
        ...(data.devices.length>1?data.devices.map(d=>button((selected===d.id?"✓ ":"")+d.name+" · "+d.transport,()=>selectDevice(d),busy||data.active,d.id)):[]),
        updates.state==="available"&&h(Row,null,h("div",{style:{borderRadius:6,padding:9,background:"#183b35",color:tint,fontWeight:700}},"★ Actualización disponible · "+updates.latest)),
        !device&&button("Actualizar mandos",refresh,busy),
        !device&&button("Diagnóstico de detección",()=>run("diagnostics"),busy),
        !device&&message&&hint(message)
      ),
      h(Section,{title:"Audio del mando"},
        h(Row,null,h("div",{style:{padding:12,background:activeHere?"#183b35":"#25323e",borderRadius:8}},
          h("div",{style:{color:activeHere?tint:"#dce6ef",fontWeight:700}},audioLabel),
          h("div",{style:{fontSize:12,marginTop:4,color:"#bdcdd9"}},policyHere&&data.auto_jack?jackLabel:"Audio por Bluetooth"),
          activeHere&&h("div",{style:{fontSize:12,marginTop:4}},toPercent(data.audio_volume)+"% · salida actual")
        )),
        toggle("Audífonos automáticos",data.auto_jack,v=>configure({device:selected,auto_jack:v}),busy||!speaker||!device?.writable||!policyHere),
        toggle("Silenciar Steam Deck con audífonos",!!data.mute_deck_on_headphones,v=>configure({device:selected,mute_deck_on_headphones:v}),busy||!speaker||!device?.writable||!policyHere),
        !bridge.active&&toggle("Parlante del mando",data.speaker_on,v=>configure({device:selected,speaker_on:v}),busy||!speaker||!device?.writable||!policyHere),
        slider("Volumen audífonos (%)"+(activeHere&&data.audio_route==="headphones"?" · activo":""),headphoneVolume,v=>changeVolume("headphones",v),0,100,busy||!speaker),
        hint("Atajo en mando: Touchpad + Arriba/Abajo (±5%)."),
        headphoneVolume>75&&hint("Volumen alto: reduce antes de conectar los audífonos."),
        slider("Volumen parlante (%)"+(activeHere&&data.audio_route==="speaker"?" · activo":""),speakerVolume,v=>changeVolume("speaker",v),0,100,busy||!speaker),
        speakerVolume===85&&hint("85% · máximo recomendado para el parlante."),
        speakerVolume>85&&h(Row,null,h("div",{style:{fontSize:12,color:"#f4bd69",padding:8,background:"#3e3023",borderRadius:5}},"⚠️ Por encima del 85%: reduce si notas distorsión o calentamiento.")),
        data.jack_error&&hint(data.jack_error),
        data.settings_error&&hint(data.settings_error),
        !data.audio_tools&&hint("Captura de audio no disponible."),
        (data.message?.startsWith("Error")||(device&&message))&&hint((data.message?.startsWith("Error")?data.message:"")+(device&&message?" · "+message:"")),
        button((advanced?"▾ ":"▸ ")+"Opciones de audio",()=>setAdvanced(x=>!x)),
        advanced&&h(R.Fragment,null,
          hint(bridge.active?"El Bridge captura solo su salida virtual; el jack tiene prioridad.":"El audio se duplica desde SteamOS. El parlante solo se activa si lo habilitas; los audífonos tienen prioridad."),
          hint("Fuente: "+(source==="@DEFAULT_MONITOR@"?"Salida predeterminada":source)),
          button("Detectar salidas de audio",refreshSources,busy||data.active),
          button((source==="@DEFAULT_MONITOR@"?"✓ ":"")+"Salida predeterminada",()=>chooseSource("@DEFAULT_MONITOR@"),busy||data.active),
          ...sources.map(s=>button((s===source?"✓ ":"")+s.replace(/\.monitor$/,""),()=>chooseSource(s),busy||data.active,s)),
          toggle("Compatibilidad antigua",compat,v=>{setCompat(v);configure({compatibility:v});},busy||data.active),
          button("Probar tono en parlante",()=>testTone("speaker"),!enabled||!speaker||data.active),
          button("Probar tono en audífonos",()=>testTone("headphones"),!enabled||!speaker||data.active),
          button("Detener todo el audio",()=>run("stop_audio"),busy||bridge.active||(!data.active&&!data.auto_jack&&!data.speaker_on)),
          button("Actualizar mandos",refresh,busy),
          button("Diagnóstico de detección",()=>run("diagnostics"),busy)
        )
      ),
      h(Section,{title:"Modo de conexión"},
        button(((bridgeOpen||bridgeRequested)?"▾ ":"▸ ")+(bridgeRequested?"Nexus Bridge · experimental":"Bluetooth normal"),()=>setBridgeOpen(x=>!x)),
        (bridgeOpen||bridgeRequested)&&h(R.Fragment,null,
          button((!bridgeRequested?"✓ ":"")+"Bluetooth normal",()=>run("configure_bridge",{mode:"native"}),busy||!bridgeRequested),
          button((bridgeRequested?"✓ ":"")+"Nexus Bridge · experimental",()=>run("configure_bridge",{mode:"bridge"}),busy||bridgeRequested),
          bridgeRequested&&h(R.Fragment,null,
            h(Row,null,h("div",{style:{padding:9,borderRadius:6,background:bridge.active?"#183b35":"#3b3328",color:bridge.active?tint:"#efc489"}},bridge.message||"Esperando mando…")),
            !bridge.descriptor&&hint("Primera vez: conecta el DS4 V2 por USB con cable de datos y guarda el descriptor."),
            !bridge.descriptor&&button("Guardar descriptor USB",()=>run("capture_bridge_descriptor"),busy),
            bridge.descriptor&&hint("Descriptor guardado. Se reconecta automáticamente por Bluetooth."),
            bridge.active&&hint("Audio: selecciona Nexus_Deck_Bridge en el mezclador o juego compatible. No es una tarjeta USB real."),
            hint("Prueba experimental: pueden aparecer dos mandos. Si hay problemas, vuelve a Bluetooth normal.")
          )
        )
      ),
      h(Section,{title:"Iluminación"},
        bridge.active&&hint("El Bridge reenvía las luces y vibración del juego; los controles manuales están deshabilitados."),
        button((ledOpen?"▾ ":"▸ ")+"LED · "+modes[mode],()=>setLedOpen(x=>!x)),
        ledOpen&&h(R.Fragment,null,
        hint("Modo actual: "+modes[mode]),
        button((mode==="auto"?"✓ ":"")+"Control del juego",()=>apply("auto"),!enabled),
        button((mode==="manual"?"✓ ":"")+"Personalizado",()=>apply("manual"),!enabled),
        button((mode==="battery"?"✓ ":"")+"Según batería",()=>apply("battery"),!enabled),
        mode==="auto"?hint("No enviamos colores propios. El juego o Steam Input decide el color si es compatible."):
          mode==="battery"?hint("Verde >50%; amarillo 21–50%; rojo ≤20%. Se actualiza al cambiar de nivel (en pausa durante audio)."):null,
        mode!=="auto"&&slider("Brillo LED (%)",brightness,setBrightness,0,100,!enabled,5),
        mode==="manual"&&h(Row,null,h("div",{style:{background:swatch,borderRadius:6,height:30,border:"1px solid #8b9aa8"}})),
        mode==="manual"&&h(Row,null,h("div",{style:{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:6}},
          ...[["Azul PS",[25,110,240]],["Blanco",[255,255,255]],["Rojo",[235,45,45]],["Verde",[45,210,95]],["Morado",[160,60,245]],["Apagado",[0,0,0]]].map(([name,c])=>
            h("button",{key:name,disabled:!enabled,onClick:()=>{setRGB(c);apply("manual",c);},style:{padding:"7px 4px",fontSize:11,color:"white",background:"#293644",border:"1px solid #46596a",borderRadius:5,display:"flex",alignItems:"center",justifyContent:"center",gap:5}},
              h("span",{style:{width:10,height:10,borderRadius:"50%",background:"rgb("+c.join(",")+")",border:"1px solid #8b9aa8",flexShrink:0}}),name)
          )
        )),
        ...(mode==="manual"?["Rojo","Verde","Azul"].map((label,i)=>slider(label,rgb[i],v=>setRGB(prev=>prev.map((c,j)=>j===i?Math.round(v):c)),0,255,!enabled)):[]),
        mode!=="auto"&&button("Aplicar iluminación",()=>apply(mode),!enabled),
        mode==="manual"&&button("Apagar luz",()=>{setRGB([0,0,0]);apply("manual",[0,0,0]);},!enabled)
      )),
      h(Section,{title:"Efectos"},
        button((effectsOpen?"▾ ":"▸ ")+"Vibración y gatillos",()=>setEffectsOpen(x=>!x)),
        effectsOpen&&h(R.Fragment,null,
        slider("Intensidad",strength,setStrength,0,100,busy||data.active),
        button("Probar vibración · 1 segundo",()=>effect("rumble"),!enabled||data.active),
        button("Probar resistencia DualSense · 3 segundos",()=>effect("trigger"),!enabled||!sense||data.active),
        button("Liberar gatillos",()=>run("effect",{device:selected,action:"trigger",value:0}),!enabled||!sense||data.active)
      )),
      h(Section,{title:"Actualizaciones"},
        hint("Versión instalada: "+updates.current),
        h(Row,null,h("div",{style:{color:updates.state==="available"?tint:"#c4d4df",fontSize:13,fontWeight:updates.state==="available"?700:400}},updates.message)),
        button(updateBusy||updates.state==="checking"?"Buscando…":"Buscar actualización",()=>updateAction("check_updates"),updateBusy||updates.state==="checking"||!updates.repository),
        updates.state==="available"&&button("Ver nueva versión en GitHub",openRelease,updateBusy),
        updates.state==="available"&&updates.release_url&&h(Row,null,h("a",{href:updates.release_url,target:"_blank",rel:"noreferrer",style:{fontSize:11,color:"#aacadb",overflowWrap:"anywhere"}},updates.release_url)),
        updates.repository&&hint("GitHub: "+updates.repository),
        !updates.locked&&button(repoOpen||!updates.repository?"▾ Repositorio GitHub":"▸ Cambiar repositorio",()=>setRepoOpen(x=>!x),updateBusy),
        !updates.locked&&(repoOpen||!updates.repository)&&h(R.Fragment,null,
          h(Row,null,ui.TextField?h(ui.TextField,{label:"Propietario/repositorio",value:repoText,onChange:e=>setRepoText(typeof e==="string"?e:e?.target?.value||"")}):h("input",{type:"text",placeholder:"https://github.com/usuario/repositorio",value:repoText,onChange:e=>setRepoText(e.target.value),style:{width:"100%",padding:8}})),
          button("Guardar repositorio",()=>updateAction("configure_updates",{repository:repoText}),updateBusy||!repoText.trim())
        ),
        updateMessage&&updateMessage!==updates.message&&hint(updateMessage)
      )
    );
  }
  return {title:h("span",{style:titleStyle},"Nexus Deck"),content:h(Content),icon:h("span",{style:{fontSize:20}},"🎮"),onDismount:()=>{}};
})
