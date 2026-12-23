(()=>{
  const byId=id=>document.getElementById(id);
  const panel=byId('quickPanel'),body=byId('quickContent');
  // Move the existing controls so credentials and installation state have one owner.
  function open(id,button){
    if(panel.open || body.hasChildNodes())return;
    const source=byId(id),auth=id==='autForm';
    byId('quickHeading').textContent=button.textContent.trim();
    const marker=document.createComment(id);
    source.replaceWith(marker);
    body.append(source);
    if(source.hidden){
      const note=document.createElement('p');
      note.textContent='اتصال دانشگاه روی این سرور فعال نیست.';
      body.append(note);
    }
    panel.addEventListener('close',()=>{
      if(auth)byId('autSecret').value='';
      marker.replaceWith(source);
      body.replaceChildren();
      button.focus({preventScroll:true});
    },{once:true});
    panel.showModal();
    panel.scrollTop=0;
    if(auth){
      if(!source.hidden)byId(byId('autName').value?'autSecret':'autName').focus();
    }else{
      byId('checkUpdate').click();
    }
  }
  byId('quickAut').onclick=e=>open('autForm',e.currentTarget);
  byId('quickUpdate').onclick=e=>open('updates',e.currentTarget);
  byId('quickClose').onclick=()=>panel.close();
})();
