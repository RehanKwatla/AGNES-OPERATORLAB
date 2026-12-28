import { useCallback, useEffect, useRef, useState } from 'react'
import { useLab } from './hooks/useLab'
import { LiveAnalysis, LiveBenchmark, LiveDashboard, LiveExecution, LiveHistory, LiveOptimization, LiveProjects, LiveSettings, LiveVerification, LiveWorkspace } from './live-panels'
import {
  Activity, ArrowRight, ArrowUpRight,
  BookOpen, Check, ChevronRight, Code2, CreditCard, FileCode2,
  Gauge, Grid2X2, HelpCircle, History, Layers3, Menu, MoreHorizontal,
  RotateCcw, Settings2, ShieldCheck, X, type LucideIcon
} from 'lucide-react'
import { OnboardingTour } from './onboarding/OnboardingTour'
import { useOnboardingTour } from './onboarding/useOnboardingTour'
import { PixelField } from './PixelField'
import { PixelEdge } from './PixelEdge'
import { PricingSection, type PricingTier } from './Pricing'

type Page = 'Landing'|'Dashboard'|'Projects'|'Operator Workspace'|'AI Analysis'|'Optimization Workspace'|'Execution Monitor'|'Verification Center'|'Benchmark Lab'|'Experiment History'|'Pricing'|'Settings'
const ORBIT_SIZE=33
const ORBIT_CELLS=Array.from({length:ORBIT_SIZE*ORBIT_SIZE},(_,i)=>{
  const x=i%ORBIT_SIZE,y=Math.floor(i/ORBIT_SIZE),dx=x-16,dy=y-16
  const inside=dx*dx+dy*dy<252
  const seed=Math.sin((x+1)*127.1+(y+1)*311.7)*43758.5453
  const random=seed-Math.floor(seed)
  const field=.5+.25*Math.sin(x*.38+y*.17)+.25*Math.cos(y*.29-x*.23)
  const tone=Math.min(3,Math.floor((random*.62+field*.38)*4))
  return {i,tone:inside&&random>.025?tone:-1}
})
const nav: {label: Page; icon: LucideIcon; group: string}[] = [
  {label:'Dashboard',icon:Grid2X2,group:'WORKSPACE'}, {label:'Projects',icon:Layers3,group:'WORKSPACE'},
  {label:'Operator Workspace',icon:Code2,group:'OPTIMIZE'}, {label:'AI Analysis',icon:Activity,group:'OPTIMIZE'},
  {label:'Optimization Workspace',icon:FileCode2,group:'OPTIMIZE'}, {label:'Execution Monitor',icon:Activity,group:'OPTIMIZE'},
  {label:'Verification Center',icon:ShieldCheck,group:'VALIDATE'}, {label:'Benchmark Lab',icon:Gauge,group:'VALIDATE'},
  {label:'Experiment History',icon:History,group:'VALIDATE'}, {label:'Pricing',icon:CreditCard,group:'SYSTEM'}, {label:'Settings',icon:Settings2,group:'SYSTEM'}
]

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return 'OP'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

function App() {
  const [page,setPage] = useState<Page>('Landing')
  const [mobileNav,setMobileNav] = useState(false)
  const [toast,setToast] = useState('')
  const [initialPrompt,setInitialPrompt] = useState('')
  const [initialOperatorName,setInitialOperatorName] = useState('')
  const [workspaceProjectId,setWorkspaceProjectId] = useState('')
  const showToast = useCallback((s:string) => { setToast(s); window.setTimeout(()=>setToast(''),2600) }, [])
  const lab = useLab(showToast)
  const [helpOpen,setHelpOpen] = useState(false)
  const helpRef = useRef<HTMLDivElement>(null)
  const [authOpen,setAuthOpen] = useState(false)
  const [authMode,setAuthMode] = useState<'login'|'register'>('login')
  const [authEmail,setAuthEmail] = useState('')
  const [authPassword,setAuthPassword] = useState('')
  const [authName,setAuthName] = useState('')
  const [pendingPage,setPendingPage] = useState<Page>('Dashboard')
  const go = useCallback((p:Page) => { if (p !== 'Operator Workspace') setWorkspaceProjectId(''); setPage(p); setMobileNav(false); setHelpOpen(false); window.scrollTo({top:0,behavior:'smooth'}) }, [])
  const tour = useOnboardingTour({
    inWorkspace: page !== 'Landing',
    token: lab.token,
    userId: lab.userId,
    isDemoMode: lab.isDemoMode,
    settingsLoaded: lab.settingsLoaded,
    serverStatus: lab.settings?.onboarding_tour_status,
    justRegistered: lab.justRegistered,
    onPersistStatus: lab.saveOnboardingStatus,
    onNavigate: go,
    notify: showToast,
    onConsumeJustRegistered: lab.consumeJustRegistered,
  })
  useEffect(() => {
    if (!helpOpen) return
    const onPointerDown = (event: MouseEvent) => {
      if (helpRef.current && !helpRef.current.contains(event.target as Node)) setHelpOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setHelpOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [helpOpen])
  const openApp = (next:Page, options?:{prompt?:string,operatorName?:string}) => {
    if (options?.prompt) setInitialPrompt(options.prompt)
    if (options?.operatorName) setInitialOperatorName(options.operatorName)
    if(!lab.token){ setPendingPage(next); setAuthOpen(true); return }
    setPage(next); window.scrollTo({top:0})
  }
  useEffect(()=>{ if(lab.token && authOpen){ setAuthOpen(false); setPage(pendingPage) } },[lab.token, authOpen, pendingPage])
  useEffect(()=>{ if(!lab.token && page!=='Landing'){ setPage('Landing') } },[lab.token, page])
  const currentGroup = (g:string) => nav.filter(n=>n.group===g)

  const submitAuth = () => {
    if (authMode === 'login') void lab.login(authEmail, authPassword)
    else void lab.register(authEmail, authPassword, authName || 'Researcher')
  }
  if(page==='Landing') return <>
    <Landing onLaunch={()=>openApp('Dashboard')} onWorkspace={(options)=>openApp('Operator Workspace', options)} catalog={lab.operators.map(item=>({name:item.name,group:item.category,detail:item.summary,tag:item.executable?item.tag:`${item.tag} · catalog only`,symbol:item.symbol}))}/>
    {authOpen && <AuthModal mode={authMode} setMode={setAuthMode} email={authEmail} setEmail={setAuthEmail} password={authPassword} setPassword={setAuthPassword} name={authName} setName={setAuthName} busy={lab.busy} error={lab.error} onClose={()=>setAuthOpen(false)} onSubmit={submitAuth} onDemo={()=>void lab.demoLogin()}/>}
  </>

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav?'sidebar-open':''}`}>
      <div className="brand"><div className="agnes-mark" aria-hidden="true"><i/><i/><i/><i/><i/><i/><i/><i/><i/></div><div className="brand-type"><strong>AGNES</strong><span>OPERATORLAB</span></div><button className="icon-button mobile-close" aria-label="Close navigation" onClick={()=>setMobileNav(false)}><X size={17}/></button></div>
      <button className="workspace-select" onClick={()=>setPage('Landing')} aria-label="Return to AGNES OperatorLab home"><div className="workspace-avatar">A</div><div className="workspace-meta"><b>Atlas Research</b><small>Back to landing</small></div></button>
      <div className="sidebar-scroll">{['WORKSPACE','OPTIMIZE','VALIDATE','SYSTEM'].map(group=><div className="nav-group" key={group}><div className="nav-label">{group}</div>{currentGroup(group).map(item=>{const Icon=item.icon;return <button key={item.label} className={`nav-item ${page===item.label?'active':''}`} onClick={()=>go(item.label)}><Icon size={16} strokeWidth={1.8}/><span>{item.label}</span>{item.label==='Execution Monitor'&&lab.busy&&<i className="nav-live"/>}</button>})}</div>)}</div>
      <div className="sidebar-bottom"><div className="usage-label"><span>EXECUTION</span><b>CPU</b></div><div className="usage-note">Sandbox on this machine</div><button className="user-row" onClick={()=>go('Settings')}><div className="user-avatar">{initials(lab.displayName)}</div><div><b>{lab.displayName}</b><small>{lab.token?'Signed in':'Sign in required'}</small></div><MoreHorizontal size={18}/></button></div>
    </aside>
    {mobileNav&&<button className="scrim" aria-label="Close navigation overlay" onClick={()=>setMobileNav(false)}/>}
    <main className="main-area">
      <header className="topbar"><div className="top-left"><button className="icon-button menu-button" aria-label="Open navigation" onClick={()=>setMobileNav(true)}><Menu size={19}/></button><div className="breadcrumbs"><span>Atlas Research</span><ChevronRight size={13}/><b>{page}</b></div></div><div className="top-actions"><div className="system-status"><i/>{lab.token==='demo-session'?'LOCAL DEMO':lab.health==='ok'?'API READY':lab.health==='offline'?'API OFFLINE':'CHECKING API'}</div><div className="help-menu-wrap" ref={helpRef}><button className="icon-button" type="button" aria-label="Help menu" aria-expanded={helpOpen} aria-haspopup="menu" onClick={()=>setHelpOpen(v=>!v)}><HelpCircle size={16}/></button>{helpOpen&&<div className="help-menu-dropdown" role="menu"><div className="help-menu-label">HELP</div><button className="help-menu-item" type="button" role="menuitem" onClick={()=>{setHelpOpen(false);tour.restartTour()}}><RotateCcw size={14}/>Restart product tour</button><div className="help-menu-divider"/><a className="help-menu-item" role="menuitem" href="https://github.com/RehanKwatla/AGNES-OPERATORLAB#readme" target="_blank" rel="noreferrer" onClick={()=>setHelpOpen(false)}><BookOpen size={14}/>Documentation</a></div>}</div><button className="top-avatar" onClick={()=>go('Settings')} aria-label="Account settings">{initials(lab.displayName)}</button></div></header>
      <div className="content-wrap">
        {page==='Dashboard'&&<LiveDashboard lab={lab} go={go}/>}
        {lab.error && <p role="alert" className="panel">{lab.error}</p>}
        {page==='Projects'&&<LiveProjects lab={lab} go={go} onOpenProject={id=>{setWorkspaceProjectId(id);go('Operator Workspace')}}/>}
        {page==='Operator Workspace'&&<LiveWorkspace lab={lab} go={go} initialProjectId={workspaceProjectId} initialPrompt={initialPrompt} initialOperatorName={initialOperatorName} onClearInitial={()=>{setInitialPrompt('');setInitialOperatorName('');setWorkspaceProjectId('')}}/>}
        {page==='AI Analysis'&&<LiveAnalysis lab={lab} go={go}/>}
        {page==='Optimization Workspace'&&<LiveOptimization lab={lab} go={go}/>}
        {page==='Execution Monitor'&&<LiveExecution lab={lab} go={go}/>}
        {page==='Verification Center'&&<LiveVerification lab={lab} go={go}/>}
        {page==='Benchmark Lab'&&<LiveBenchmark lab={lab} go={go}/>}
        {page==='Experiment History'&&<LiveHistory lab={lab} go={go}/>}
        {page==='Pricing'&&<PricingSection embedded onSelectPlan={(tier:PricingTier, billing)=>showToast(`${tier.name} (${billing}) selected — billing coming soon.`)}/>}
        {page==='Settings'&&<LiveSettings lab={lab} onRestartTour={tour.restartTour} tourStatus={tour.status}/>}
      </div>
      <footer className="app-footer"><span>AGNES OPERATORLAB <i className="footer-pixel"/> Numerical optimization workspace</span><span>{lab.token==='demo-session'?'DEMO SESSION':lab.token?'API CONNECTED':'SIGN IN REQUIRED'} · v1.0.0</span></footer>
    </main>
    <OnboardingTour
      isOpen={tour.isOpen}
      stepIndex={tour.stepIndex}
      isDemoMode={lab.isDemoMode}
      reducedMotion={Boolean(lab.settings?.reduced_motion)}
      onNext={tour.nextStep}
      onBack={tour.prevStep}
      onSkip={tour.skipTour}
      onFinish={tour.finishTour}
    />
    {toast&&<div className="toast" role="status"><Check size={15}/>{toast}</div>}
  </div>
}

function AuthModal({mode,setMode,email,setEmail,password,setPassword,name,setName,busy,error,onClose,onSubmit,onDemo}:{mode:'login'|'register',setMode:(mode:'login'|'register')=>void,email:string,setEmail:(value:string)=>void,password:string,setPassword:(value:string)=>void,name:string,setName:(value:string)=>void,busy:boolean,error:string,onClose:()=>void,onSubmit:()=>void,onDemo:()=>void}){
  return <div className="modal-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)onClose()}}><section className="modal" role="dialog" aria-modal="true" aria-labelledby="auth-title"><div className="modal-head"><div><small>OPERATORLAB</small><h2 id="auth-title">{mode==='login'?'Sign in':'Create account'}</h2></div><button className="icon-button" aria-label="Close dialog" onClick={onClose}><X size={17}/></button></div>{mode==='register'&&<><label className="field-label" htmlFor="auth-name">Name</label><input id="auth-name" className="text-field" value={name} onChange={event=>setName(event.target.value)}/></>}<label className="field-label" htmlFor="auth-email">Email</label><input id="auth-email" className="text-field" type="email" autoComplete="username" value={email} onChange={event=>setEmail(event.target.value)}/><label className="field-label" htmlFor="auth-password">Password</label><input id="auth-password" className="text-field" type="password" autoComplete={mode==='login'?'current-password':'new-password'} value={password} onChange={event=>setPassword(event.target.value)}/>{error&&<p role="alert">{error}</p>}<p className="field-hint">Use the demo account to access the live workspace, create projects, and run experiments.</p><div className="modal-actions"><button className="button button-secondary" type="button" disabled={busy} onClick={onDemo}>Use demo account</button><button className="button button-quiet" type="button" onClick={()=>setMode(mode==='login'?'register':'login')}>{mode==='login'?'Create account':'Use an existing account'}</button><button className="button button-primary" type="button" disabled={busy||!email||password.length<8} onClick={onSubmit}>{busy?'Please wait':'Continue'}</button></div></section></div>
}

const landingOps = [
  {name:'Blocked GEMM',group:'Matrix',detail:'Cache-aware dense matrix multiplication',tag:'MATRIX · O(n³)',symbol:'▦'},
  {name:'Sparse GEMM',group:'Matrix',detail:'Sparse matrix multiplication · CSR',tag:'SPARSE · CSR',symbol:'▤'},
  {name:'Batched GEMM',group:'Matrix',detail:'Grouped matrix products across batches',tag:'BATCH · GPU',symbol:'▧'},
  {name:'Tiled attention',group:'Neural',detail:'Memory-efficient scaled dot product',tag:'NEURAL · GPU',symbol:'◈'},
  {name:'Flash attention',group:'Neural',detail:'Fused attention with tiled memory access',tag:'NEURAL · FUSED',symbol:'◉'},
  {name:'Layer normalization',group:'Neural',detail:'Stable normalization across feature axes',tag:'NEURAL · VECTOR',symbol:'⊙'},
  {name:'Radix-4 FFT',group:'Signal',detail:'Factorized fast Fourier transform',tag:'SIGNAL · O(n log n)',symbol:'⌁'},
  {name:'2D FFT',group:'Signal',detail:'Separable transform for image workloads',tag:'SIGNAL · 2D',symbol:'▦'},
  {name:'FIR convolution',group:'Signal',detail:'Windowed finite impulse response filter',tag:'SIGNAL · FIR',symbol:'∿'},
  {name:'Tree reduction',group:'Vector',detail:'Parallel reduction with stable accumulation',tag:'VECTOR · SIMD',symbol:'⊞'},
  {name:'Prefix scan',group:'Vector',detail:'Parallel inclusive and exclusive scan',tag:'VECTOR · SCAN',symbol:'⇶'},
  {name:'Dot product',group:'Vector',detail:'Fused multiply and accumulate reduction',tag:'VECTOR · FMA',symbol:'·'},
  {name:'Stencil 3D',group:'Stencil',detail:'Local neighborhood updates on a grid',tag:'STENCIL · 3D',symbol:'▧'},
  {name:'Finite difference',group:'Stencil',detail:'Grid-based derivatives with fixed spacing',tag:'STENCIL · PDE',symbol:'▥'},
  {name:'Laplacian 3D',group:'Stencil',detail:'3D second derivative over a voxel grid',tag:'STENCIL · 3D',symbol:'▦'},
]
const demoQueries = ['Find the bottleneck in a 4096 × 4096 matrix multiply','Compare tiled and baseline attention kernels','Verify FFT output within 1e−6 tolerance','Optimize sparse CSR traversal for cache locality']
const marqueeLogos: { name: string; icon: React.ReactNode }[] = [
  { name: 'Python', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><path d="M12 3H8.5A2.5 2.5 0 0 0 6 5.5V9h6v1.5H5.5A2.5 2.5 0 0 0 3 13v3.5A2.5 2.5 0 0 0 5.5 19H8v-3.5A2.5 2.5 0 0 1 10.5 13H15a2 2 0 0 0 2-2V5.5A2.5 2.5 0 0 0 14.5 3H12Z"/><circle cx="9.2" cy="6" r="0.9" fill="currentColor" stroke="none"/><path d="M12 21h3.5a2.5 2.5 0 0 0 2.5-2.5V15h-6v-1.5h6.5A2.5 2.5 0 0 0 21 11V7.5A2.5 2.5 0 0 0 18.5 5H16v3.5A2.5 2.5 0 0 1 13.5 11H9a2 2 0 0 0-2 2v5.5A2.5 2.5 0 0 0 9.5 21H12Z"/><circle cx="14.8" cy="18" r="0.9" fill="currentColor" stroke="none"/></svg> },
  { name: 'SciPy', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M7.5 15.5c1.2-3.5 2.5-7 4.5-7s3.3 7 4.5 0"/></svg> },
  { name: 'NumPy', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><path d="M12 3 20 7.5v9L12 21 4 16.5v-9L12 3Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/></svg> },
  { name: 'PyTorch', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><path d="M16.2 7.8A6.5 6.5 0 1 1 7.5 9.5L12 4l1.5 1.5"/><circle cx="15.5" cy="5.5" r="1.1" fill="currentColor" stroke="none"/></svg> },
  { name: 'JAX', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><rect x="4" y="4" width="6.5" height="6.5"/><rect x="13.5" y="4" width="6.5" height="6.5"/><rect x="8.75" y="13.5" width="6.5" height="6.5"/></svg> },
  { name: 'CUDA', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><rect x="4" y="4" width="16" height="16"/><rect x="8.5" y="8.5" width="7" height="7"/><path d="M9 2v2M15 2v2M9 20v2M15 20v2M2 9h2M2 15h2M20 9h2M20 15h2"/></svg> },
  { name: 'OpenMP', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17M3.5 12h17M6 6l12 12M18 6 6 12"/></svg> },
  { name: 'Eigen', icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true"><path d="M6 4H4v16h2M18 4h2v16h-2"/><path d="M8 9h8M8 15h8M12 9v6"/></svg> },
]

function Landing({onLaunch,onWorkspace,catalog}:{onLaunch:()=>void,onWorkspace:(options?:{prompt?:string,operatorName?:string})=>void,catalog:{name:string,group:string,detail:string,tag:string,symbol:string}[]}) {
  const [query,setQuery]=useState(''); const [queryIndex,setQueryIndex]=useState(0); const [typedPrompt,setTypedPrompt]=useState(''); const [filter,setFilter]=useState('All'); const [mobileOpen,setMobileOpen]=useState(false); const [notice,setNotice]=useState(''); const [activeStep,setActiveStep]=useState(0); const [orbitPaused,setOrbitPaused]=useState(false)
  const workflowSteps = [
    {cls:'s1',num:'01',label:'Configure workload',detail:'Define Sparse GEMM dimensions (m, k, n), sparsity density, random seed, and absolute tolerance atol.',x:118,y:148},
    {cls:'s2',num:'02',label:'Analyze bottlenecks',detail:'Send baseline code to server-side Agnes AI for static structural findings without exposing credentials.',x:185,y:328},
    {cls:'s3',num:'03',label:'Optimize candidate',detail:'Inspect baseline vs. suggested code side-by-side and approve or edit a candidate before execution.',x:620,y:118},
    {cls:'s4',num:'04',label:'Verify accuracy',detail:'Execute in an isolated python -I subprocess against the SciPy CSR oracle; speedup is published only on pass.',x:660,y:314},
  ]
  useEffect(()=>{if(orbitPaused||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;const id=window.setInterval(()=>setActiveStep(s=>(s+1)%4),3200);return()=>window.clearInterval(id)},[orbitPaused])
  useEffect(()=>{if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;let alive=true;let i=0;let deleting=false;let timer:number;const tick=()=>{if(!alive)return;const word=demoQueries[queryIndex];if(!deleting){i++;setTypedPrompt(word.slice(0,i));if(i>=word.length){deleting=true;timer=window.setTimeout(tick,1800);return}}else{i--;setTypedPrompt(word.slice(0,i));if(i<=0){deleting=false;setQueryIndex(n=>(n+1)%demoQueries.length)}}timer=window.setTimeout(tick,deleting?18:38)};timer=window.setTimeout(tick,700);return()=>{alive=false;window.clearTimeout(timer)}},[queryIndex])
  const flash=(text:string)=>{setNotice(text);window.setTimeout(()=>setNotice(''),2800)}
  const movePixelField=(event:React.PointerEvent<HTMLElement>)=>{const bounds=event.currentTarget.getBoundingClientRect();const x=((event.clientX-bounds.left)/bounds.width-.5)*30;const y=((event.clientY-bounds.top)/bounds.height-.5)*22;event.currentTarget.style.setProperty('--parallax-x',`${x}px`);event.currentTarget.style.setProperty('--parallax-y',`${y}px`);event.currentTarget.style.setProperty('--parallax-far-x',`${x*.45}px`);event.currentTarget.style.setProperty('--parallax-far-y',`${y*.45}px`)}
  const resetPixelField=(event:React.PointerEvent<HTMLElement>)=>{event.currentTarget.style.removeProperty('--parallax-x');event.currentTarget.style.removeProperty('--parallax-y');event.currentTarget.style.removeProperty('--parallax-far-x');event.currentTarget.style.removeProperty('--parallax-far-y')}
  const moveOrbit=(event:React.PointerEvent<HTMLDivElement>)=>{const bounds=event.currentTarget.getBoundingClientRect();const x=((event.clientX-bounds.left)/bounds.width-.5)*36;const y=((event.clientY-bounds.top)/bounds.height-.5)*28;event.currentTarget.style.setProperty('--orbit-x',`${x}px`);event.currentTarget.style.setProperty('--orbit-y',`${y}px`)}
  const resetOrbit=(event:React.PointerEvent<HTMLDivElement>)=>{event.currentTarget.style.removeProperty('--orbit-x');event.currentTarget.style.removeProperty('--orbit-y')}
  const cards=catalog.length?catalog:landingOps
  const visible=cards.filter(o=>filter==='All'||o.group===filter)
  const submit=(e:React.FormEvent)=>{e.preventDefault();if(!query.trim()){flash('Enter a workload prompt to preview it locally');return}onWorkspace({prompt:query.trim()})}
  const links=[['Operators','#operators'],['Workflow','#workflow'],['Benchmarks','#benchmarks'],['Pricing','#pricing'],['Docs','#docs']]
  return <div className="landing">
    <section className="lp-hero" id="top" onPointerMove={movePixelField} onPointerLeave={resetPixelField}><PixelField /><header className="lp-header"><a className="lp-brand" href="#top" aria-label="AGNES OperatorLab home"><span className="lp-mark">▦</span><span><b>AGNES</b><small>OPERATORLAB</small></span></a><button className="lp-menu" onClick={()=>setMobileOpen(v=>!v)} aria-label="Toggle navigation">☰</button><nav className={mobileOpen?'lp-nav open':'lp-nav'}>{links.map(([label,href])=><a key={label} href={href} onClick={()=>setMobileOpen(false)}>{label}</a>)}</nav><button className="lp-launch" onClick={onLaunch}>Launch workspace <ArrowUpRight size={15}/></button></header>
      <div className="lp-hero-content"><div className="lp-eyebrow"><i/> NUMERICAL OPERATOR OPTIMIZATION</div><h1>Better operators<br/>for <span className="lp-highlight">AI workloads</span></h1><p className="lp-subtitle">Find bottlenecks, compare optimized candidates, and verify numerical accuracy.</p>
        <form className="lp-search-frame" onSubmit={submit}><span className="lp-corner tl">+</span><span className="lp-corner tr">+</span><span className="lp-corner bl">+</span><span className="lp-corner br">+</span><div className="lp-search"><span className="lp-search-icon">⌁</span><input aria-label="Describe a numerical workload" value={query} onChange={e=>setQuery(e.target.value)} placeholder={typedPrompt||'Describe a numerical workload to optimize'}/><button aria-label="Preview workload"><ArrowRight size={19}/></button></div></form><div className="lp-try"><span>TRY A WORKLOAD</span>{['Matrix multiply','Attention kernel','FFT transform','Sparse reduction'].map((q,i)=><button key={q} onClick={()=>{setQuery(demoQueries[i]);setQueryIndex(i)}}>{q}</button>)}</div>
      </div><div className="lp-trusted"><span>BUILT FOR NUMERICAL WORKLOADS</span><div className="lp-marquee"><div className="lp-marquee-track">{[...marqueeLogos,...marqueeLogos].map((item,i)=><b key={`${item.name}-${i}`}>{item.icon}<span>{item.name}</span></b>)}</div></div></div><div className="lp-hero-bottom-rail"/>
    </section>
    <PixelEdge from="#0b21e2" to="#ffffff" />
    <section className="lp-section lp-directory" id="operators"><div className="lp-container"><div className="lp-directory-head"><div><div className="lp-kicker">OPERATOR CATALOG</div><h2>Operators<br/>for real workloads</h2><div className="lp-metrics"><div><b>{cards.length}</b><span>Operator kernels</span></div><div><b>{cards.filter(item => !item.tag.includes('catalog only')).length}</b><span>Executable kernels</span></div></div><button className="lp-dark-button" onClick={()=>onWorkspace()}>Explore operators <ArrowUpRight size={15}/></button></div><div className="lp-operators"><div className="lp-filters">{['All','Matrix','Neural','Signal','Vector','Stencil'].map(f=><button className={filter===f?'active':''} onClick={()=>setFilter(f)} key={f}>{f}</button>)}</div><span className="lp-grid-critter" aria-hidden="true"/><div className="lp-op-grid">{visible.map(o=><button className="lp-op-card" key={o.name} onClick={()=>onWorkspace({operatorName:o.name})}><span className="lp-op-icon">{o.symbol}</span><span className="lp-op-copy"><b>{o.name}</b><small>{o.detail}</small><code>{o.tag}</code></span><ArrowUpRight size={15}/></button>)}</div><p className="lp-local-note">Same catalogue as the workspace. Kernels marked catalog only cannot be executed.</p></div></div></div></section>
    <section className="lp-section lp-workflow" id="workflow"><div className="lp-container"><div className="lp-kicker">A REPEATABLE ENGINEERING LOOP</div><h2>From workload to verified candidate</h2><div className="lp-orbit" onPointerMove={moveOrbit} onPointerLeave={event=>{resetOrbit(event);setOrbitPaused(false)}} onPointerEnter={()=>setOrbitPaused(true)}><div className="lp-rings"/><svg className="lp-orbit-svg" viewBox="0 0 800 445" fill="none" aria-hidden="true"><circle cx="400" cy="222.5" r="142" stroke="#d8dcff" strokeDasharray="3 7" className="lp-orbit-ring-spin"/><polygon points="118,148 185,328 660,314 620,118" className="lp-orbit-loop"/><g className="lp-orbit-sat-group"><rect x="539" y="219.5" width="6" height="6" fill="#0b21e2"/></g>{workflowSteps.map((step,idx)=><g key={step.num}><line x1="400" y1="222.5" x2={step.x} y2={step.y} className={`lp-orbit-ray ${activeStep===idx?'active':''}`}/><rect x={step.x-2.5} y={step.y-2.5} width="5" height="5" fill={activeStep===idx?'#0b21e2':'#c4c9dd'}/></g>)}</svg><div className="lp-globe" aria-hidden="true">{ORBIT_CELLS.map(cell=><i key={cell.i} className={cell.tone<0?'':`shade-${cell.tone}`}/>)}</div>{workflowSteps.map((step,idx)=><button type="button" key={step.num} className={`lp-step ${step.cls} ${activeStep===idx?'active':''}`} onClick={()=>setActiveStep(idx)} onFocus={()=>setOrbitPaused(true)} onBlur={()=>setOrbitPaused(false)}><b>{step.num}</b><span>{step.label}</span></button>)}</div><p className="lp-workflow-copy">{workflowSteps[activeStep].detail}<br/><button type="button" className="text-link" style={{marginTop:8,display:'inline-flex'}} onClick={()=>onWorkspace()}>Open {workflowSteps[activeStep].label.toLowerCase()} in workspace <ArrowRight size={13}/></button></p></div></section>
    <PixelEdge from="#ffffff" to="#0b21e2" />
    <section className="lp-section lp-three" id="benchmarks"><PixelField variant="band" /><div className="lp-container"><div className="lp-kicker">OPERATORLAB WORKFLOW</div><h2>Optimize in 3 steps</h2><div className="lp-three-grid">{[
      ['01 / DEFINE','Describe the workload','Set dimensions, data type, objective, and numerical tolerance.','INPUT · SPARSE GEMM'],['02 / ANALYZE','Inspect the bottleneck','Ask Agnes on the server. A finding is not a measured bottleneck.','STORED WITH THE EXPERIMENT'],['03 / VERIFY','Compare and verify','A run compares the candidate with the SciPy reference.','SPEEDUP ONLY AFTER A PASS']
    ].map((s,i)=><article className="lp-three-card" key={s[0]}><div className="lp-preview"><div className="lp-preview-head"><span>{s[0]}</span><i/><i/><i/></div>{i===0?<div className="lp-form-preview"><span>Operator</span><b>Sparse GEMM</b><span>Dimensions</span><b>Set in the workspace</b><div className="lp-blue-line"/></div>:i===1?<div className="lp-bars">{[42,64,51,78,57,92,68,84,49,73,60,95].map((h,j)=><i key={j} style={{height:`${h}%`}}/>)}</div>:<div className="lp-verify"><b>BASELINE <span>recorded</span></b><b>CANDIDATE <span>recorded</span></b><b>TOLERANCE <span>checked</span></b></div>}</div><div className="lp-step-label">STEP {i+1}</div><h3>{s[1]}</h3><p>{s[2]}</p><code>{s[3]}</code></article>)}</div><p className="lp-sim-disclaimer">This layout does not show a measured speedup. Recorded samples appear after a signed-in run.</p></div></section>
    <PixelEdge from="#0b21e2" to="#ffffff" />
    <section className="lp-section lp-compare"><div className="lp-container"><div className="lp-kicker">ENGINEERING TRADE-OFFS</div><h2>Designed for the optimization loop</h2><div className="lp-table-scroll"><table><thead><tr><th>CAPABILITY</th><th className="lp-agnes-col">AGNES OperatorLab</th><th>Manual tuning</th><th>General profiler</th></tr></thead><tbody>{[['Candidate comparison','Side-by-side runs','Manual notes','Profiling views'],['Numerical tolerance','Explicit verification','Manual test setup','Usually external'],['Workload configuration','Reusable operator setup','Per-project scripts','Tool-specific'],['Result history','Experiment workspace','Local files','Profiler sessions']].map(row=><tr key={row[0]}>{row.map((c,i)=><td className={i===1?'lp-agnes-col':''} key={c}>{c}</td>)}</tr>)}</tbody></table></div><p className="lp-sim-disclaimer">Signed-in Sparse GEMM runs execute and record verification. This page does not invent a speedup.</p><div className="lp-banner"><PixelField variant="band" /><div><b>Bring your next workload into focus</b><span>Configure, inspect, compare, and verify in one engineering workspace.</span></div><button onClick={onLaunch}>Launch workspace <ArrowUpRight size={15}/></button></div></div></section>
    <PixelEdge from="#ffffff" to="#0b21e2" />
    <PricingSection onSelectPlan={(tier, billing)=>{ if(tier.id==='team'){ flash(`Research Team (${billing}) — contact us for lab onboarding.`); return } flash(`${tier.name} (${billing}) selected — launching workspace.`); onLaunch() }} />
    <PixelEdge from="#f8f8fa" to="#0b21e2" />
    <section className="lp-closing" id="docs" onPointerMove={movePixelField} onPointerLeave={resetPixelField}><PixelField /><div className="lp-container"><div className="lp-kicker">AGNES OPERATORLAB</div><h2>Make numerical work<br/><span className="lp-highlight">measurably better</span></h2><p>Start with a workload. Leave with a candidate you can inspect and verify.</p><div className="lp-closing-actions"><button onClick={onLaunch}>Launch workspace <ArrowUpRight size={15}/></button><a href="#workflow">Read the workflow <ArrowRight size={14}/></a></div></div></section><PixelEdge from="#0b21e2" to="#010101" />
    <footer className="lp-footer"><div className="lp-container"><div className="lp-footer-main"><a className="lp-brand" href="#top"><span className="lp-mark">▦</span><span><b>AGNES</b><small>OPERATORLAB</small></span></a><div><b>PRODUCT</b><a href="#operators">Operators</a><a href="#workflow">Workflow</a><a href="#benchmarks">Benchmarks</a><a href="#pricing">Pricing</a></div><div><b>WORKSPACE</b><button onClick={onLaunch}>Launch workspace</button><a href="https://github.com/RehanKwatla/AGNES-OPERATORLAB#readme" target="_blank" rel="noreferrer">Documentation</a></div><div><b>ABOUT</b><a href="#top">Numerical optimization</a><a href="#workflow">Verification rules</a></div></div><div className="lp-footer-bottom"><span>© 2026 AGNES OPERATORLAB</span><span>MEASURED RESULTS APPEAR IN THE SIGNED-IN WORKSPACE</span></div></div></footer>
    {notice&&<div className="lp-toast" role="status">{notice}</div>}
  </div>
}

export default App



