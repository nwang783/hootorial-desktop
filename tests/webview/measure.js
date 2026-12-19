// Opt-in test with cached speech models, synthetic audio and no microphone or speakers.
window.measureHoot = async function() {
  const receive = window.hootReceive
  const send = (type,id,fields={})=>window.__TAURI__.core.invoke('send',{line:JSON.stringify({type,id,...fields})})
  try {
    await new Promise((resolve,reject)=>{
      window.hootReceive=event=>{
        receive(event)
        if(event.id===80001 && event.type==='voice.ready'){
          void send('voice.speak',80002,{text:'Which terms does the three multiply?'})
        }
        if(event.id===80002 && event.type==='voice.synthesized')resolve()
        if(event.type==='voice.failed'||event.type==='voice.outputError')reject(Error(event.type))
      }
      void send('voice.prepare',80001,{size:'medium',detector:'firered',voice:'af_heart'})
    })
  } finally {
    window.hootReceive=receive
  }
}
