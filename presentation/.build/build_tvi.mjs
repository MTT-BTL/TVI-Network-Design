import fs from 'node:fs/promises';
import path from 'node:path';
import { Presentation, PresentationFile } from '/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
import { defineLayoutSlot, fillLayoutSlot, addSlideNumber } from '/Users/admin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1204.11421/skills/presentations/container_tools/native_layout_slots.mjs';
import { resolvePresentationFont, makeSpeakerNotesParagraphs, finalizePresentation } from '/Users/admin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1204.11421/skills/presentations/container_tools/artifact_tool_utils.mjs';

const root='/Users/admin/TVI-HA-live-demo/TVI-Network-Design';
process.env.RUNTIME_NODE_MODULES='/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const dir=path.join(root,'presentation/.build');
const skill='/Users/admin/.codex/plugins/cache/openai-primary-runtime/presentations/26.1204.11421/skills/presentations';
const plan=JSON.parse(await fs.readFile(path.join(root,'presentation/slide_plan.json'),'utf8'));
const font=resolvePresentationFont({fontFamily:'Arial'});
const pres=Presentation.create({slideSize:{width:1280,height:720}});
const C={navy:'#102D46',blue:'#176B9B',teal:'#16867C',red:'#BC434B',muted:'#536879',pale:'#EDF4F8',gray:'#CBD6DF',white:'#FFFFFF'};
const master=pres.masters.add('TVI Body');
const layout=pres.layouts.add('Design diagram');layout.setParentLayoutId(master.id);
const titleSlot=defineLayoutSlot(layout,{name:'Title',type:'title',index:0,position:{left:64,top:40,width:1152,height:56},style:{fontFamily:font,fontSize:'30pt',bold:true,color:C.navy,insets:0}});
const subSlot=defineLayoutSlot(layout,{name:'Subtitle',type:'subtitle',index:1,position:{left:64,top:110,width:1152,height:60},style:{fontFamily:font,fontSize:'18pt',color:C.muted,insets:0}});
const sourceSlot=defineLayoutSlot(layout,{name:'Source',type:'body',index:2,position:{left:64,top:677,width:1090,height:22},style:{fontFamily:font,fontSize:'9.5pt',italic:true,color:C.muted,insets:0}});
addSlideNumber(master,{position:{left:1180,top:677,width:36,height:22},style:{fontFamily:font,fontSize:'11pt',color:C.muted,alignment:'right',insets:0}});
const coverMaster=pres.masters.add('TVI Cover');const coverLayout=pres.layouts.add('Cover');coverLayout.setParentLayoutId(coverMaster.id);
const coverTitle=defineLayoutSlot(coverLayout,{name:'Title',type:'title',index:0,position:{left:64,top:150,width:650,height:250},style:{fontFamily:font,fontSize:'42pt',bold:true,color:C.white,insets:0}});
const coverSub=defineLayoutSlot(coverLayout,{name:'Subtitle',type:'subtitle',index:1,position:{left:68,top:430,width:620,height:90},style:{fontFamily:font,fontSize:'22pt',color:'#B8D6E2',insets:0}});

function txt(s,text,x,y,w,h,size=18,color=C.navy,bold=false,name='Label'){
 const sh=s.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});
 sh.text=text;sh.text.style={fontFamily:font,fontSize:`${size}pt`,color,bold,insets:0,verticalAlignment:'middle'};return sh;
}
function node(s,text,x,y,w=240,h=76,color=C.blue,fill=C.pale){
 const sh=s.shapes.add({name:'Network node '+text.replaceAll('\n',' '),geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:color,width:1.6}});
 sh.text=text;sh.text.style={fontFamily:font,fontSize:'18pt',color,bold:true,alignment:'center',verticalAlignment:'middle',insets:8};return sh;
}
function link(s,a,b,color=C.gray,dash=false,arrow=false,from='bottom',to='top'){
 return s.shapes.connect(a,b,{kind:'straight',fromSide:from,toSide:to,line:{style:dash?'dashed':'solid',fill:color,width:2.2},...(arrow?{tail:{type:'triangle',width:'sm',length:'sm'}}:{})});
}
function line(s,x,y,w,color=C.gray){return s.shapes.add({name:'Exhibit separator',geometry:'line',position:{left:x,top:y,width:w,height:0},line:{style:'solid',fill:color,width:1}})}
function note(s,text,y=610){txt(s,text,64,y,1150,46,15,C.muted);}
function newPage(i){
 const s=pres.slides.add({layoutId:layout.id});s.background.fill=C.white;
 fillLayoutSlot(s,titleSlot,plan[i].title);fillLayoutSlot(s,subSlot,plan[i].subtitle);
 fillLayoutSlot(s,sourceSlot,'Nguồn: Đề bài TVI, mô hình cấu hình và log kiểm chứng GNS3');
 return s;
}
const pages=[];
// 1: minimal engineering cover with native network illustration.
{
 const s=pres.slides.add({layoutId:coverLayout.id});s.background.fill=C.navy;
 fillLayoutSlot(s,coverTitle,'TVI\nThiết kế mạng\ndoanh nghiệp');fillLayoutSlot(s,coverSub,'Vấn đề, lựa chọn thiết kế\nvà bằng chứng chức năng');
 txt(s,'Đồ án mạng doanh nghiệp',68,72,700,40,17,'#83BCCB');
 txt(s,'05/12/2026',68,590,500,40,17,'#B8D6E2');
 const pts=[[835,210],[1055,140],[1010,350],[805,450],[1120,525]];
 const circles=pts.map(([x,y],i)=>s.shapes.add({name:'Network illustration '+i,geometry:'ellipse',position:{left:x,top:y,width:54,height:54},fill:i===2?'#61C9B7':'#214F6B',line:{style:'solid',fill:'#61C9B7',width:2}}));
 for(const [a,b] of [[0,1],[0,2],[0,3],[1,2],[2,3],[2,4],[3,4]])link(s,circles[a],circles[b],'#396E87',false,false,'right','left');
 pages.push(s);
}
// 2: problems to design decisions, no implementation commands.
{
 const s=newPage(1);txt(s,'VẤN ĐỀ TỪ ĐỀ BÀI',80,190,470,40,18,C.muted,true);txt(s,'QUYẾT ĐỊNH THIẾT KẾ',730,190,470,40,18,C.blue,true);
 const rows=[['Mạng phẳng, miền lỗi rộng','Chia VLAN theo vùng'],['Guest/IoT khác mức tin cậy','ACL theo luồng nghiệp vụ'],['Mất một gateway làm gián đoạn','Cặp gateway HSRP'],['Cấu hình tay khó lặp lại','Mô hình Python và log']];
 rows.forEach(([a,b],i)=>{const y=255+i*82;const l=txt(s,a,80,y,480,58,21);const r=txt(s,b,730,y,470,58,21,C.blue,true);link(s,l,r,C.gray,false,true,'right','left');});
 note(s,'Mục tiêu tải và SLA trong đề cần một kế hoạch đo riêng, không suy ra từ ping.');pages.push(s);
}
// 3: abstracted logical underlay, each site dual attached.
{
 const s=newPage(2);const cloud=node(s,'Hai underlay ISP-A và ISP-B',310,195,660,92,C.blue);
 const sites=[node(s,'TP.HCM\nCampus và DC',65,395,335,125),node(s,'Hà Nội\nR&D và AI',472,395,335,125),node(s,'Đà Nẵng\nLOG và IoT',880,395,335,125)];
 for(const box of sites)link(s,cloud,box,C.blue);
 txt(s,'Hai router biên/site',68,540,335,38,17,C.muted);txt(s,'Hai router biên/site',475,540,335,38,17,C.muted);txt(s,'Hai router biên/site',883,540,335,38,17,C.muted);
 note(s,'Sơ đồ logic rút gọn. EXT là mạng ngoài mô phỏng; MPLS hiện là handoff L2.');pages.push(s);
}
// 4: actual campus relations; LACP exists at the core pair, not an invented Dist pair.
{
 const s=newPage(3);const c1=node(s,'Core01',160,190,270,65),c2=node(s,'Core02',800,190,270,65);
 link(s,c1,c2,C.teal,false,false,'right','left');txt(s,'LACP',548,199,140,34,17,C.teal,true);
 const d1=node(s,'Dist01\nHSRP Active',160,350,270,85),d2=node(s,'Dist02\nHSRP Standby',800,350,270,85,C.teal);
 [c1,c2].forEach(c=>[d1,d2].forEach(d=>link(s,c,d,C.gray)));
 const a1=node(s,'ASW Finance',160,530,270,65),a2=node(s,'ASW Guest',800,530,270,65);
 [d1,d2].forEach(d=>[a1,a2].forEach(a=>link(s,d,a,C.blue)));
 
 note(s,'Các nhãn Active/Standby mô tả baseline. Trunk theo VLAN, Rapid PVST định vị root.');pages.push(s);
}
// 5: addressing blocks and routing roles.
{
 const s=newPage(4);[['TP.HCM','10.10.0.0/16','2001:db8:10::/48'],['Hà Nội','10.20.0.0/16','2001:db8:20::/48'],['Đà Nẵng','10.30.0.0/16','2001:db8:30::/48']].forEach(([site,v4,v6],i)=>{
  const x=65+i*405;node(s,site,x,195,335,62);txt(s,v4,x+18,280,320,42,20);txt(s,v6,x+18,330,320,42,18,C.blue);
 });
 const lan=node(s,'VLAN / subnet',85,475,290,76),ospf=node(s,'OSPF nội site',495,475,290,76),bgp=node(s,'BGP ở biên',905,475,290,76);
 link(s,lan,ospf,C.blue,false,true,'right','left');link(s,ospf,bgp,C.blue,false,true,'right','left');
 note(s,'IPv4 chia VLSM trong từng site. IPv6 dùng /64 cho mỗi VLAN và lọc summary trước redistribution.');pages.push(s);
}
// 6: full-mesh overlay, explicitly scoped.
{
 const s=newPage(5);const a=node(s,'TP.HCM',480,195,320,78),hn=node(s,'Hà Nội',95,455,320,78),dn=node(s,'Đà Nẵng',865,455,320,78);
 link(s,a,hn,C.blue,false,false,'left','top');link(s,a,dn,C.blue,false,false,'right','top');link(s,hn,dn,C.teal,false,false,'right','left');
 txt(s,'GRE / IPsec',110,315,245,40,20,C.blue,true);txt(s,'GRE / IPsec',975,315,240,40,20,C.blue,true);txt(s,'Luồng liên chi nhánh trực tiếp',450,550,480,40,18,C.teal,true);
 note(s,'BGP trao đổi prefix. GRE tạo tunnel; IPsec bảo vệ tunnel. Chưa có controller SD-WAN.');pages.push(s);
}
// 7: existing DC topology and its single-homed servers.
{
 const s=newPage(6);const p1=node(s,'Spine01',405,190,270,65),p2=node(s,'Spine02',870,190,270,65,C.teal);
 const l1=node(s,'Leaf01',405,365,270,70),l2=node(s,'Leaf02',870,365,270,70);
 [p1,p2].forEach(p=>[l1,l2].forEach(l=>link(s,p,l,p===p1?C.blue:C.teal)));
 txt(s,'Fabric L3',75,340,230,50,20,C.muted,true);txt(s,'Uplink campus\nđược lược đi',75,400,230,76,17,C.muted);
 const app=node(s,'APP / INFRA',405,535,270,65),db=node(s,'DB',870,535,270,65);link(s,l1,app,C.blue);link(s,l2,db,C.blue);
 note(s,'Đã thử mất uplink Leaf01–Spine01. Chưa có EVPN-VXLAN; mỗi server hiện gắn một leaf.');pages.push(s);
}
// 8: directional policies, not broad product claims.
{
 const s=newPage(7);const rows=[['Guest','Corporate','Chặn',false],['IoT','LOG / nghiệp vụ','Cho phép',true],['DMZ','Corporate','Chặn khởi tạo',false],['APP','DB','Cho phép, có phản hồi',true]];
 rows.forEach(([a,b,label,ok],i)=>{let y=205+i*95;const l=node(s,a,90,y,260,65),r=node(s,b,880,y,300,65);link(s,l,r,ok?C.teal:C.red,!ok,ok,'right','left');txt(s,label,430,y+10,380,45,18,ok?C.teal:C.red,true).fill=C.white;});
 note(s,'IoT bị chặn tới quản trị. Finance được gọi DMZ. DB bị hạn chế khởi tạo ngược sang APP.');pages.push(s);
}
// 9: two parallel mechanisms, minimal jargon.
{
 const s=newPage(8);txt(s,'CHÍNH SÁCH VOICE',75,190,510,36,18,C.blue,true);txt(s,'QUY TRÌNH CẤU HÌNH',710,190,510,36,18,C.teal,true);
 const v=node(s,'Subnet Voice',125,255,390,68),m=node(s,'LAN ingress WAN Edge\nĐánh dấu EF',125,370,390,92),q=node(s,'WAN queue\nPriority 20%',125,515,390,75);
 link(s,v,m,C.blue,false,true);link(s,m,q,C.blue,false,true);
 const labels=['Mô hình Python','Xuất config','Deploy, backup','Kiểm tra, lưu log'];let prev;
 labels.forEach((t,i)=>{const n=node(s,t,745,245+i*92,390,61,C.teal);if(prev)link(s,prev,n,C.teal,false,true);prev=n;});
 note(s,'Đã xác nhận marking và class counter. Chưa đo độ trễ VoIP dưới tải nghẽn.');pages.push(s);
}
// 10: measured outcomes as editable values, scope visible.
{
 const s=newPage(9);const values=[['20','VLAN đã kiểm tra'],['42','Kiểm tra gateway v4/v6'],['6','Ca liên site qua 2 ISP'],['8 + 8','IPv4 + IPv6 được mark']];
 values.forEach(([v,l],i)=>{const x=80+(i%2)*625,y=205+Math.floor(i/2)*190;txt(s,v,x,y,500,90,52,C.blue,true);txt(s,l,x,y+92,510,50,20);});
 note(s,'63 node, 102 link. Counter EF tăng 16 ở mỗi WAN Edge TP.HCM; đây là kiểm chứng chức năng.');pages.push(s);
}
// 11: live demo picture; commands remain in notes and terminal cards.
{
 const s=newPage(10);const d1=node(s,'Dist01\nActive trước lỗi',225,220,320,95),d2=node(s,'Dist02\nActive khi chuyển',735,220,320,95,C.teal);
 const g=node(s,'ASW Guest',225,430,320,70),f=node(s,'ASW Finance',735,430,320,70);
 [d1,d2].forEach(d=>[g,f].forEach(a=>link(s,d,a,C.gray)));
 txt(s,'Guest có gateway',225,540,330,40,20,C.teal,true);txt(s,'Guest tới Finance: chặn',735,540,430,40,20,C.red,true);
 note(s,'Chọn bài 4 rồi 5 trong menu. Sau khi giả lập lỗi, khôi phục SVI và kiểm tra ở bài 6.');pages.push(s);
}
// 12: honest boundary and next engineering steps.
{
 const s=newPage(11);txt(s,'PHẠM VI ĐÃ CÓ BẰNG CHỨNG',80,195,520,44,18,C.blue,true);txt(s,'BƯỚC HOÀN THIỆN TIẾP',720,195,500,44,18,C.teal,true);
 const left=['Dual-stack và đường liên site','ACL giữ khi đổi gateway','Dự phòng một uplink spine','IaC và log kiểm chứng'];
 const right=['EVPN-VXLAN và dual-homing leaf','SD-WAN, NGFW / ZTNA, wireless','Dịch vụ DHCP / DNS theo ứng dụng','Đo tải, latency, jitter và SLA'];
 left.forEach((x,i)=>txt(s,x,80,275+i*75,540,55,20));right.forEach((x,i)=>txt(s,x,720,275+i*75,510,55,20));
 note(s,'Lab chưa chứng minh tải 10/40 Gbps hoặc uptime 99,99%. Các mục tiêu này cần phép đo riêng.');pages.push(s);
}
for(let i=0;i<pages.length;i++)pages[i].speakerNotes.text=makeSpeakerNotesParagraphs({cues:[`Thời lượng dự kiến: ${plan[i].seconds} giây`,plan[i].speech],sources:plan[i].sources});
await fs.mkdir(dir,{recursive:true});
for(let i=0;i<pages.length;i++){
 const png=await pres.export({slide:pages[i],format:'png',scale:1});await fs.writeFile(path.join(dir,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidate=path.join(dir,'candidate-v3.pptx');await(await PresentationFile.exportPptx(pres)).save(candidate);
const result=await finalizePresentation({workspaceDir:root,candidatePath:candidate,finalPath:path.join(root,'presentation/output/TVI_Design_Present.pptx'),
 explicitTotalSlideCount:12,maxTotalSlideCount:12,requiredNativeTableOwnerSlides:[],requiredNativeChartOwnerSlides:[],
 fontPolicy:{basis:'design',families:[font]},pythonExecutable:'/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry'],verifyArtifactToolImport:true,
 receiptPath:path.join(dir,'validation.json')});
console.log(JSON.stringify(result));
