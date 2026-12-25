/* Smoke test for the legacy React factory; no Steam Deck hardware required. */
const fs=require("fs"), vm=require("vm"), assert=require("assert");
const script=fs.readFileSync(require("path").join(__dirname,"../dist/index.js"),"utf8");
function render(speakerVolume,headphoneVolume,active,update,connected=true){
  let index=0;
  const d={id:"/dev/hidraw42",key:"a",name:"DualShock 4 V2",transport:"Bluetooth",writable:true,speaker:true,battery:65,pid:0x09cc};
  const values=[{devices:connected?[d]:[],active,audio_volume:50,audio_route:"speaker",audio_device:d.id,policy_device:d.id,auto_jack:true,speaker_on:active,jack_connected:false,audio_tools:true,updates:update},d.id,speakerVolume,headphoneVolume];
  const React={createElement:(type,props,...children)=>({type,props,children}),useState:v=>[index<values.length?values[index++]:((index++),v),()=>{}],useEffect:()=>{},useRef:v=>({current:v}),Fragment:"fragment"};
  const window={SP_REACT:React,DFL:{ToggleField:"toggle",SliderField:"slider"}};
  const factory=vm.runInNewContext(script,{window,Promise});
  const plugin=factory({});
  const tree=plugin.content.type();
  const json=JSON.stringify(tree);
  if(!connected)assert(json.includes("Diagnóstico de detección"));
  assert(json.includes("Audífonos automáticos"));
  assert(json.includes("Parlante del mando"));
  assert(json.includes("Buscar actualización"));
  assert.strictEqual(json.includes("★ Actualización disponible"),update?.state==="available");
  if(update?.state==="available")assert(json.includes("Ver nueva versión en GitHub"));
  assert(!json.includes("Enviar audio del sistema"));
  assert(json.includes('"max":100'));
  assert.strictEqual(json.includes("máximo recomendado"),speakerVolume===85);
  assert.strictEqual(json.includes("Por encima del 85%"),speakerVolume>85);
  assert.strictEqual(json.includes("Parlante activo"),active);
  assert.doesNotThrow(()=>plugin.onDismount());
}
render(23,10,false); render(85,10,true); render(100,100,true);
render(23,10,false,{current:"0.2.6",state:"available",latest:"0.2.7",repository:"example/NexusDeck",release_url:"https://github.com/example/NexusDeck/releases/tag/v0.2.7",message:"Nueva versión disponible: 0.2.7"});
render(23,10,false,undefined,false);
console.log("Interfaz: 5 escenarios superados.");
