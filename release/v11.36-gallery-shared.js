// Shared gallery UI for MBA V11.36. HD payload is fetched only on demand.
function mba841Image(v){return typeof v==='string'&&v.length<=666700&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(v)?v:'';}
function mba841Cards(rows,admin=false){const items=Object.entries(rows||{}).filter(([,p])=>mba841Image(p?.imageData)).sort((a,b)=>(b[1].createdAt||0)-(a[1].createdAt||0));if(!items.length)return '<p class="helper">No photos available.</p>';return '<div class="mba841-grid">'+items.map(([id,p])=>'<article class="mba841-photo"><img loading="lazy" src="'+mba841Image(p.imageData)+'" alt="'+mba841Esc(p.title||'Photo')+'"><b>'+mba841Esc(p.title||'Photo')+'</b><small>'+(p.hdAvailable===true?'HD available when enabled':'Standard')+'</small><div class="mba841-actions">'+[['view','View'],['download','Download'],['share','Share']].map(([a,l])=>'<button type="button" data-mba841-photo="'+a+'" data-mba841-id="'+mba841Esc(id)+'">'+l+'</button>').join('')+'</div>'+(admin?mba841AdminPhoto(id,p):'')+'</article>').join('')+'</div>';}
async function mba841FileAction(action,id,tid,p){
 const preview=mba841Image(p?.imageData);if(!preview)throw Error('Photo unavailable.');let image=preview,hd=false;
 if(p.hdAvailable===true){try{const x=await get(ref(db,'v3/galleryHdV1136/'+tid+'/'+id));if(mba841Image(x.val())){image=x.val();hd=true;}}catch{}}
 if(!mba841PhotoCurrent(tid,id))return;
 const name=(String(p.title||'MBA Photo').replace(/[^\w\u0d00-\u0d7f -]/g,'').trim().slice(0,70)||'MBA Photo')+(hd?'-HD':'-Standard')+'.jpg';
 if(action==='view'){let d=document.getElementById('mba841-photo-dialog');if(!d){d=document.createElement('dialog');d.id='mba841-photo-dialog';document.body.append(d);}d.innerHTML='<div class="mba841-actions"><button type="button" data-mba841-close>Close ×</button><small>'+(hd?'HD':'Standard')+'</small></div><img alt="Photo" src="'+image+'">';if(!d.open)d.showModal();return;}
 const blob=await(await fetch(image)).blob(),file=new File([blob],name,{type:'image/jpeg'});
 if(!mba841PhotoCurrent(tid,id))return;
 if(action==='share'&&navigator.canShare?.({files:[file]})){try{await navigator.share({files:[file],title:name});return;}catch(e){if(e.name==='AbortError')return;}}
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);if(action==='share')alert('Image downloaded. Share the file using your phone.');
}
function mba841ClosePhoto(){const d=document.getElementById('mba841-photo-dialog');if(d){if(d.open)d.close();d.replaceChildren();}}
document.addEventListener('click',e=>{if(e.target.closest('[data-mba841-close]'))mba841ClosePhoto();});
