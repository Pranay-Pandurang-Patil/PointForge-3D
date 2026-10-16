import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { PLYLoader } from 'three/addons/loaders/PLYLoader.js';

const $ = id => document.getElementById(id);
const viewport = $('viewport');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#111827');
const camera = new THREE.PerspectiveCamera(50, 1, 0.001, 1e9);
camera.position.set(3, 2.5, 4);
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.domElement.style.width = '100%'; renderer.domElement.style.height = '100%'; renderer.domElement.style.display = 'block';
viewport.prepend(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.dampingFactor = .07;
scene.add(new THREE.HemisphereLight(0xffffff, 0x455066, 2));
const keyLight = new THREE.DirectionalLight(0xffffff, 2.2); keyLight.position.set(4, 7, 5); scene.add(keyLight);
const axes = new THREE.AxesHelper(1); scene.add(axes);
let activeObject = null, currentId = null, currentMeta = null, wireframe = false, originalFile = null;
const loader = new PLYLoader();

function resize() { const w = Math.max(1, viewport.clientWidth), h = Math.max(1, viewport.clientHeight); camera.aspect = w/h; camera.updateProjectionMatrix(); renderer.setSize(w,h,false); }
new ResizeObserver(resize).observe(viewport); resize();
function animate() { requestAnimationFrame(animate); controls.update(); renderer.render(scene,camera); } animate();
function log(message, type='ok') { const row=document.createElement('div'); row.className='logline'; const dot=document.createElement('span'); dot.textContent=type==='error'?'●':'●'; dot.style.color=type==='error'?'#d94f59':'#23a16d'; row.append(dot,document.createTextNode(' '+new Date().toLocaleTimeString()+' — '+message)); $('log').prepend(row); }
function toast(message, error=false) { const t=$('toast'); t.textContent=message; t.classList.toggle('error',error); t.classList.remove('hidden'); clearTimeout(toast.timer); toast.timer=setTimeout(()=>t.classList.add('hidden'),4200); }
async function api(url, options={}) { const res=await fetch(url,options); let data; try { data=await res.json(); } catch { throw new Error(`Server returned HTTP ${res.status}.`); } if(!res.ok) throw new Error(data.error||`Request failed (${res.status}).`); return data; }
function materialFor(geometry) { const hasColor=geometry.hasAttribute('color'); const isMesh=geometry.index && geometry.index.count>0; if(isMesh) return new THREE.MeshStandardMaterial({color:hasColor?0xffffff:0x91b4ff, vertexColors:hasColor, side:THREE.DoubleSide, wireframe}); return new THREE.PointsMaterial({size:Number($('pointSize').value), vertexColors:hasColor, color:hasColor?0xffffff:0x8db4ff, sizeAttenuation:true}); }
function clearObject() { if(activeObject) { scene.remove(activeObject); activeObject.traverse(o=>{o.geometry?.dispose(); if(Array.isArray(o.material))o.material.forEach(m=>m.dispose());else o.material?.dispose();}); activeObject=null; } }
function displayGeometry(geometry, metadata) {
  clearObject(); geometry.computeBoundingBox();
  const center=new THREE.Vector3(); geometry.boundingBox?.getCenter(center); geometry.translate(-center.x,-center.y,-center.z);
  const isMesh=!!(geometry.index && geometry.index.count>0);
  if(isMesh) { geometry.computeVertexNormals(); activeObject=new THREE.Mesh(geometry,materialFor(geometry)); }
  else activeObject=new THREE.Points(geometry,materialFor(geometry));
  scene.add(activeObject); $('viewport').querySelector('.viewport-empty')?.classList.add('hidden');
  fitCamera(); updateMetadata(metadata); $('statusText').textContent=`Loaded ${metadata.vertex_count.toLocaleString()} vertices`; $('viewerSubtitle').textContent=metadata.kind==='mesh'?'Polygon mesh':'Point cloud';
}
function fitCamera() { if(!activeObject)return; const box=new THREE.Box3().setFromObject(activeObject), size=box.getSize(new THREE.Vector3()), center=box.getCenter(new THREE.Vector3()); const max=Math.max(size.x,size.y,size.z,0.1); controls.target.copy(center); camera.position.copy(center).add(new THREE.Vector3(max*1.6,max*1.2,max*1.8)); camera.near=Math.max(max/10000,0.00001); camera.far=max*100; camera.updateProjectionMatrix(); controls.update(); }
function updateMetadata(m) { currentMeta=m; $('kind').textContent=m.kind==='mesh'?'Polygon mesh':'Point cloud'; $('vertices').textContent=Number(m.vertex_count).toLocaleString(); $('faces').textContent=Number(m.face_count).toLocaleString(); $('dimensions').textContent=m.size.map(n=>Number(n).toPrecision(3)).join(' · '); $('boundsMin').textContent=m.bounds.min.map(n=>Number(n).toPrecision(4)).join(', '); $('boundsMax').textContent=m.bounds.max.map(n=>Number(n).toPrecision(4)).join(', '); $('colors').textContent=m.has_colors?'Available':'Not detected'; }
async function parseAndDisplay(url, metadata) { const res=await fetch(url); if(!res.ok)throw new Error('Could not fetch PLY geometry for preview.'); const buffer=await res.arrayBuffer(); const geometry=loader.parse(buffer); if(!geometry.getAttribute('position')||geometry.getAttribute('position').count===0)throw new Error('The PLY file has no readable vertex positions.'); displayGeometry(geometry,metadata); }
async function chooseFile(file) {
  if(!file.name.toLowerCase().endsWith('.ply')) { toast('Please select a .ply file.',true); return; }
  if(file.size===0){toast('The selected file is empty.',true);return;}
  if(file.size>300*1024*1024){toast('Maximum upload size is 300 MB.',true);return;}
  originalFile=file; $('fileName').textContent=file.name; $('fileSize').textContent=(file.size/1048576).toFixed(2)+' MB'; $('fileInfo').classList.remove('hidden'); $('drop').classList.add('hidden');
  const form=new FormData(); form.append('file',file);
  try { toast('Reading and validating PLY…'); const data=await api('/api/upload',{method:'POST',body:form}); currentId=data.id; await parseAndDisplay(data.preview_url,data.metadata); log(`Loaded ${file.name} (${data.metadata.kind}, ${data.metadata.vertex_count.toLocaleString()} vertices).`); toast('PLY loaded successfully.'); }
  catch(err){ $('drop').classList.remove('hidden'); $('fileInfo').classList.add('hidden'); currentId=null; log(err.message,'error'); toast(err.message,true); }
}
async function applyOperation(operation, params={}) {
  if(!currentId){toast('Upload a PLY file first.',true);return;}
  try { toast('Processing geometry…'); const data=await api(`/api/process/${currentId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation,params})}); await parseAndDisplay(data.preview_url,data.metadata); log(`${operation.replaceAll('_',' ')} completed. ${data.metadata.vertex_count.toLocaleString()} vertices remain.`); toast('Operation completed.'); }
  catch(err){log(err.message,'error');toast(err.message,true);}
}
$('fileInput').addEventListener('change',e=>{if(e.target.files[0])chooseFile(e.target.files[0]);e.target.value='';});
const drop=$('drop'); drop.addEventListener('dragover',e=>{e.preventDefault();drop.classList.add('drag');}); drop.addEventListener('dragleave',()=>drop.classList.remove('drag')); drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('drag');if(e.dataTransfer.files[0])chooseFile(e.dataTransfer.files[0]);});
$('clearFile').addEventListener('click',()=>{clearObject();currentId=null;currentMeta=null;originalFile=null;$('fileInfo').classList.add('hidden');$('drop').classList.remove('hidden');$('viewport').querySelector('.viewport-empty')?.classList.remove('hidden');['kind','vertices','faces','dimensions','boundsMin','boundsMax','colors'].forEach(id=>$(id).textContent='—');$('statusText').textContent='No model loaded';$('viewerSubtitle').textContent='Waiting for geometry';log('Active file cleared.');});
$('pointSize').addEventListener('input',e=>{ $('pointSizeLabel').textContent=Number(e.target.value).toFixed(3); if(activeObject?.isPoints)activeObject.material.size=Number(e.target.value); });
document.querySelectorAll('.swatch').forEach(btn=>btn.addEventListener('click',()=>{document.querySelectorAll('.swatch').forEach(b=>b.classList.remove('selected'));btn.classList.add('selected');scene.background.set(btn.dataset.bg);viewport.style.background=btn.dataset.bg;}));
$('resetView').addEventListener('click',fitCamera); $('fitBtn').addEventListener('click',fitCamera);
$('axesBtn').addEventListener('click',()=>{axes.visible=!axes.visible;$('axesBtn').classList.toggle('active',axes.visible);});
$('wireBtn').addEventListener('click',()=>{wireframe=!wireframe;$('wireBtn').classList.toggle('active',wireframe);if(activeObject?.isMesh)activeObject.material.wireframe=wireframe;});
$('translateBtn').addEventListener('click',()=>applyOperation('translate',{offset:[Number($('tx').value),Number($('ty').value),Number($('tz').value)]}));
$('scaleBtn').addEventListener('click',()=>applyOperation('scale',{factor:Number($('scaleFactor').value)}));
$('rotateBtn').addEventListener('click',()=>applyOperation('rotate',{axis:[0,1,0],degrees:Number($('rotateDegrees').value)}));
$('downsampleBtn').addEventListener('click',()=>applyOperation('voxel_downsample',{voxel_size:Number($('voxelSize').value)}));
$('duplicatesBtn').addEventListener('click',()=>applyOperation('remove_duplicates'));
$('exportBtn').addEventListener('click',async()=>{if(!currentId){toast('Upload a PLY file first.',true);return;}try{const data=await api(`/api/export/${currentId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({format:$('exportFormat').value})});const a=document.createElement('a');a.href=data.url;a.download=data.filename;document.body.appendChild(a);a.click();a.remove();log(`Exported ${data.format} as ${data.filename}.`);toast(`Exported ${data.format}.`);}catch(err){log(err.message,'error');toast(err.message,true);}});
$('clearLog').addEventListener('click',()=>{$('log').innerHTML='';log('Activity log cleared.');});
window.addEventListener('beforeunload',()=>{clearObject();renderer.dispose();});
