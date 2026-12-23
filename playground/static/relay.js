// One tab, one live socket. Reuse the selected MuJoCo timeline without serializing it.
let pending;
export function relay(socket,id,history){
  if(pending)pending.socket.close();
  const item={socket,id,history};
  pending=item;
  socket.onopen=socket.onmessage=socket.onclose=null;
  item.timeout=setTimeout(()=>{
    if(pending===item){socket.close();pending=undefined}
  },12000);
}
export function accept(id){
  if(!pending||pending.id!==id)return;
  const item=pending;
  pending=undefined;
  clearTimeout(item.timeout);
  if(item.socket.readyState===WebSocket.OPEN)return item;
}
