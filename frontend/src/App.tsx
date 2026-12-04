import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Activity, ArrowDownToLine, ArrowRight, BarChart3, CheckCircle2, CircleAlert, Database, FileSpreadsheet, FileText, Fingerprint, LoaderCircle, LogIn, LogOut, Plus, RefreshCw, ShieldCheck, Sparkles, UploadCloud, WandSparkles, X } from 'lucide-react'
import AuthorMenu from './components/AuthorMenu'
import { clearToken, downloadFile, getToken, request, setToken } from './api'
import type { Analysis, ChartMeta, DatasetResult } from './types'

type AuthResponse = { access_token: string; email: string }
type SavedDataset = { id: string; name: string; rows: number; columns: number; created_at: string }

function fmt(n: number) { return new Intl.NumberFormat('en-IN').format(n) }

export default function App() {
  const [token, setTokenState] = useState(getToken())
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [authMode, setAuthMode] = useState<'login'|'signup'>('signup')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [dataset, setDataset] = useState<DatasetResult | null>(null)
  const [saved, setSaved] = useState<SavedDataset[]>([])
  const [dragging, setDragging] = useState(false)
  const [numericImputation, setNumericImputation] = useState('median')
  const [categoricalImputation, setCategoricalImputation] = useState('mode')
  const [dropDuplicates, setDropDuplicates] = useState(true)
  const [capOutliers, setCapOutliers] = useState(false)
  const [cleaning, setCleaning] = useState(false)
  const [activeTab, setActiveTab] = useState<'overview'|'columns'|'clean'>('overview')

  async function refreshSaved() {
    try { setSaved(await request<SavedDataset[]>('/api/datasets')) } catch { /* auth may have expired */ }
  }
  useEffect(() => { if (token) refreshSaved() }, [token])

  async function submitAuth(e: FormEvent) {
    e.preventDefault(); setError(''); setNotice('')
    if (authMode === 'signup' && (password.length < 10 || !/[A-Za-z]/.test(password) || !/\d/.test(password))) {
      setError('Use at least 10 characters with at least one letter and one number.'); return
    }
    setBusy(true)
    try {
      const result = await request<AuthResponse>(`/api/auth/${authMode}`, { method: 'POST', body: JSON.stringify({ email, password }) })
      setToken(result.access_token); setTokenState(result.access_token); setEmail(result.email); setPassword('')
      setNotice('You are signed in. Upload a dataset to begin.')
    } catch (err) { setError(err instanceof Error ? err.message : 'Authentication failed.') }
    finally { setBusy(false) }
  }

  async function upload(file?: File) {
    if (!file) return
    setError(''); setNotice('')
    const ext = file.name.toLowerCase().split('.').pop()
    if (!['csv','xlsx','xls'].includes(ext || '')) { setError('Choose a CSV, XLSX or XLS file.'); return }
    if (file.size > 25 * 1024 * 1024) { setError('The file exceeds the 25 MB upload limit.'); return }
    setBusy(true)
    try {
      const form = new FormData(); form.append('file', file)
      const result = await request<DatasetResult>('/api/datasets/upload', { method: 'POST', body: form })
      setDataset(result); setActiveTab('overview'); await refreshSaved()
      setNotice(`Analysis complete for ${file.name}.`)
    } catch (err) { setError(err instanceof Error ? err.message : 'Upload failed.') }
    finally { setBusy(false) }
  }

  async function openDataset(id: string) {
    setError(''); setNotice(''); setBusy(true)
    try { setDataset(await request<DatasetResult>(`/api/datasets/${id}/analysis`)); setActiveTab('overview') }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not load dataset.') }
    finally { setBusy(false) }
  }

  async function cleanData() {
    if (!dataset) return
    setError(''); setNotice(''); setCleaning(true)
    try {
      const result = await request<{rows_before:number; rows_after:number; columns:number; cleaning_notes:string[]; analysis:Analysis; charts:ChartMeta[]}>(`/api/datasets/${dataset.id}/clean`, {
        method: 'POST',
        body: JSON.stringify({ numeric_imputation: numericImputation, categorical_imputation: categoricalImputation, drop_duplicates: dropDuplicates, cap_iqr_outliers: capOutliers })
      })
      setDataset({ ...dataset, rows: result.rows_after, columns: result.columns, analysis: result.analysis, charts: result.charts })
      setNotice(`Cleaning complete: ${result.rows_before.toLocaleString()} rows → ${result.rows_after.toLocaleString()} rows. Review the operations before using this data.`)
      setActiveTab('overview')
    } catch (err) { setError(err instanceof Error ? err.message : 'Cleaning failed.') }
    finally { setCleaning(false) }
  }

  function logout() { clearToken(); setTokenState(''); setDataset(null); setSaved([]); setNotice('Signed out.') }

  if (!token) return (
    <div className="auth-page">
      <header className="topbar auth-topbar"><a className="brand" href="#"><span className="brand-mark"><Activity size={18}/></span><span>insightforge<span className="brand-period">.</span></span></a><span className="topbar-note">A considered workspace for your data</span><AuthorMenu/></header>
      <main className="auth-layout">
        <section className="auth-story">
          <div className="eyebrow"><span className="eyebrow-line"/> DATA ANALYSIS WORKBENCH</div>
          <h1>Make sense of<br/><em>what you have.</em></h1>
          <p className="story-copy">A practical place to inspect raw datasets, find quality issues, explore patterns and turn your analysis into a report you can share.</p>
          <div className="story-points">
            <div><span className="point-icon"><BarChart3 size={18}/></span><span><strong>Explore with context</strong><small>Distributions, relationships and quality checks.</small></span></div>
            <div><span className="point-icon"><WandSparkles size={18}/></span><span><strong>Clean with intention</strong><small>Choose transformations and keep a record of them.</small></span></div>
            <div><span className="point-icon"><FileText size={18}/></span><span><strong>Leave with evidence</strong><small>Download a PDF report with charts and findings.</small></span></div>
          </div>
          <div className="auth-footnote"><ShieldCheck size={15}/> Your workspace is private to your account.</div>
        </section>
        <section className="auth-panel">
          <div className="auth-form-head"><span className="section-kicker">{authMode === 'signup' ? 'GET STARTED' : 'WELCOME BACK'}</span><h2>{authMode === 'signup' ? 'Create your workspace' : 'Sign in to your workspace'}</h2><p>{authMode === 'signup' ? 'One account for your datasets and reports.' : 'Pick up where your analysis left off.'}</p></div>
          <form onSubmit={submitAuth} className="auth-form">
            <label>Email address<input type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={e=>setEmail(e.target.value)} required maxLength={254}/></label>
            <label>Password<input type="password" autoComplete={authMode === 'signup' ? 'new-password' : 'current-password'} placeholder={authMode === 'signup' ? 'At least 10 characters' : 'Your password'} value={password} onChange={e=>setPassword(e.target.value)} required minLength={authMode === 'signup' ? 10 : 1} maxLength={128}/></label>
            {authMode === 'signup' && <p className="field-hint">Use 10+ characters, including a letter and a number.</p>}
            {error && <div className="alert error"><CircleAlert size={16}/>{error}</div>}
            {notice && <div className="alert success"><CheckCircle2 size={16}/>{notice}</div>}
            <button className="button primary auth-submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={17}/> : authMode === 'signup' ? <ArrowRight size={17}/> : <LogIn size={17}/>} {authMode === 'signup' ? 'Create account' : 'Sign in'}</button>
          </form>
          <div className="auth-switch">{authMode === 'signup' ? 'Already have an account?' : 'New to InsightForge?'} <button onClick={()=>{setAuthMode(authMode==='signup'?'login':'signup');setError('')}}>{authMode === 'signup' ? 'Sign in' : 'Create an account'}</button></div>
          <div className="auth-legal">By continuing, you agree to use only data you are authorized to process.</div>
        </section>
      </main>
      <footer className="site-footer"><span>INSIGHTFORGE / DATA WORKSPACE</span><span>Built for careful analysis, not guesswork.</span></footer>
    </div>
  )

  const a = dataset?.analysis
  const chartUrl = (name: string) => `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/datasets/${dataset?.id}/charts/${name}`
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#"><span className="brand-mark"><Activity size={18}/></span><span>insightforge<span className="brand-period">.</span></span></a>
        <div className="workspace-label">WORKSPACE</div>
        <button className="side-link active"><Database size={17}/> Data overview</button>
        <button className="side-link" onClick={()=>setActiveTab('columns')}><FileSpreadsheet size={17}/> Column explorer</button>
        <button className="side-link" onClick={()=>setActiveTab('clean')}><WandSparkles size={17}/> Data cleaning</button>
        <div className="sidebar-divider"/>
        <div className="workspace-label">YOUR DATASETS <span>{saved.length}</span></div>
        <div className="dataset-list">
          {saved.map(d=><button key={d.id} className={`dataset-link ${dataset?.id===d.id?'selected':''}`} onClick={()=>openDataset(d.id)}><FileSpreadsheet size={15}/><span><strong>{d.name}</strong><small>{fmt(d.rows)} rows · {d.columns} cols</small></span></button>)}
          {!saved.length && <p className="empty-side">Your uploaded datasets will appear here.</p>}
        </div>
        <div className="sidebar-bottom"><div className="privacy-note"><ShieldCheck size={16}/><span><strong>Private by default</strong><small>Only your account can access your files.</small></span></div><button className="side-link logout" onClick={logout}><LogOut size={16}/> Sign out</button></div>
      </aside>

      <main className="main-area">
        <header className="main-topbar"><div className="breadcrumbs">Workspace <span>/</span> {dataset ? dataset.name : 'Overview'}</div><div className="topbar-actions"><span className="signed-in"><span className="online-dot"/>{email || 'Signed in'}</span><AuthorMenu/></div></header>
        <div className="page-content">
          <section className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line"/> DATA WORKSPACE</div><h1>{dataset ? 'Dataset overview' : 'Your data, in focus.'}</h1><p>{dataset ? `A first-pass analysis of ${dataset.name}. Review the signals, then decide what to do next.` : 'Start with a file. Leave with a clearer picture.'}</p></div>{dataset && <button className="button outline" onClick={()=>downloadFile(`/api/datasets/${dataset.id}/report.pdf`,'insightforge_report.pdf').catch(e=>setError(e.message))}><ArrowDownToLine size={16}/> Export PDF</button>}</section>
          {error && <div className="alert error page-alert"><CircleAlert size={16}/>{error}<button onClick={()=>setError('')} aria-label="Dismiss"><X size={15}/></button></div>}
          {notice && <div className="alert success page-alert"><CheckCircle2 size={16}/>{notice}<button onClick={()=>setNotice('')} aria-label="Dismiss"><X size={15}/></button></div>}

          {!dataset ? <section className="welcome-grid">
            <div className={`upload-panel ${dragging?'dragging':''}`} onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);upload(e.dataTransfer.files[0])}}>
              <div className="upload-icon"><UploadCloud size={24}/></div><h2>Bring in a dataset</h2><p>Upload a CSV or Excel file to generate an initial profile, visualizations and a downloadable report.</p>
              <label className="button primary upload-button"><Plus size={17}/> Choose a file<input type="file" accept=".csv,.xlsx,.xls" hidden onChange={e=>upload(e.target.files?.[0])}/></label>
              <div className="file-rules"><span><CheckCircle2 size={14}/> CSV, XLSX, XLS</span><span><CheckCircle2 size={14}/> Up to 25 MB</span></div>
              {busy && <div className="upload-progress"><LoaderCircle size={16} className="spin"/> Reading data and building your report…</div>}
            </div>
            <div className="welcome-side">
              <div className="mini-section"><span className="section-kicker">WHAT YOU GET</span><h3>From raw file to useful context.</h3><div className="mini-row"><span className="mini-number">01</span><div><strong>Data quality snapshot</strong><p>Missing values, duplicates, cardinality and potential outliers.</p></div></div><div className="mini-row"><span className="mini-number">02</span><div><strong>Exploratory charts</strong><p>Numeric distributions, category counts and correlations.</p></div></div><div className="mini-row"><span className="mini-number">03</span><div><strong>Portable report</strong><p>A PDF with findings, column summaries and embedded plots.</p></div></div></div>
              <div className="supported-note"><Fingerprint size={17}/><span><strong>Files stay in your workspace</strong><small>This self-hosted build stores data on the server running InsightForge.</small></span></div>
            </div>
          </section> : <>
            <div className="dataset-meta"><div className="dataset-file-icon"><FileSpreadsheet size={19}/></div><div className="dataset-meta-main"><strong>{dataset.name}</strong><span>Uploaded dataset <span className="meta-separator">·</span> {a ? new Date(a.generated_at).toLocaleString() : 'Analysis ready'}</span></div><button className="button subtle" onClick={()=>{setDataset(null);setNotice('')}}><Plus size={16}/> New dataset</button><button className="button outline compact" onClick={()=>openDataset(dataset.id)}><RefreshCw size={15}/> Refresh</button></div>
            <div className="tabs" role="tablist"><button className={activeTab==='overview'?'current':''} onClick={()=>setActiveTab('overview')}>Overview</button><button className={activeTab==='columns'?'current':''} onClick={()=>setActiveTab('columns')}>Column explorer <span>{a?.columns_detail.length || 0}</span></button><button className={activeTab==='clean'?'current':''} onClick={()=>setActiveTab('clean')}>Clean data</button></div>

            {a && activeTab==='overview' && <>
              <section className="metric-grid">
                <Metric label="ROWS ANALYZED" value={fmt(a.rows)} note="Records in this dataset" icon={<Database size={17}/>}/>
                <Metric label="COLUMNS" value={fmt(a.columns)} note={`${a.numeric_columns} numeric · ${a.categorical_columns} categorical`} icon={<FileSpreadsheet size={17}/>}/>
                <Metric label="MISSING CELLS" value={fmt(a.missing_cells)} note={a.rows*a.columns ? `${(100*a.missing_cells/(a.rows*a.columns)).toFixed(2)}% of all cells` : 'No cells'} icon={<CircleAlert size={17}/>} tone={a.missing_cells?'amber':'green'}/>
                <Metric label="DUPLICATE ROWS" value={fmt(a.duplicate_rows)} note={`${a.memory_mb} MB estimated in memory`} icon={<Fingerprint size={17}/>} tone={a.duplicate_rows?'amber':'green'}/>
              </section>
              <section className="section-block"><div className="section-title-row"><div><span className="section-kicker">FIRST PASS</span><h2>What stands out</h2><p>Automated checks to help decide where to look closer.</p></div><span className="result-count">{a.findings.length} observations</span></div>
                <div className="findings-list">{a.findings.map((f,i)=><div className="finding" key={i}><span className={`finding-icon ${f.severity}`}>{f.severity==='success'?<CheckCircle2 size={17}/>:f.severity==='warning'?<CircleAlert size={17}/>:<Sparkles size={17}/>}</span><div><strong>{f.title}</strong><p>{f.detail}</p></div><span className={`finding-tag ${f.severity}`}>{f.severity==='warning'?'Review':f.severity==='success'?'Looks good':'Note'}</span></div>)}</div>
              </section>
              <section className="section-block"><div className="section-title-row"><div><span className="section-kicker">EXPLORE</span><h2>Charts & distributions</h2><p>Generated from the first-pass dataset profile.</p></div><span className="result-count">{dataset.charts.length} charts</span></div>
                {dataset.charts.length ? <div className="chart-grid">{dataset.charts.map(chart=><article className="chart-panel" key={chart.name}><div className="chart-panel-head"><div><h3>{chart.title}</h3><p>{chart.description}</p></div><button className="icon-button" title="Open chart in new tab" onClick={()=>window.open(chartUrl(chart.name),'_blank','noopener,noreferrer')}><ArrowDownToLine size={16}/></button></div><ChartImage url={chartUrl(chart.name)} alt={chart.title} /></article>)}</div> : <div className="empty-charts">No charts were generated for these columns. Try a dataset with numerical or categorical features.</div>}
              </section>
              <section className="bottom-cta"><div className="cta-icon"><FileText size={20}/></div><div><strong>Take the analysis with you</strong><p>Export the summary, data-quality findings, column profile and generated charts as a PDF.</p></div><button className="button primary" onClick={()=>downloadFile(`/api/datasets/${dataset.id}/report.pdf`,'insightforge_report.pdf').catch(e=>setError(e.message))}><ArrowDownToLine size={16}/> Download report</button></section>
            </>}

            {a && activeTab==='columns' && <section className="section-block column-section"><div className="section-title-row"><div><span className="section-kicker">SCHEMA & DISTRIBUTIONS</span><h2>Column explorer</h2><p>Review type, missingness, unique values and a compact summary for each column.</p></div></div><div className="table-wrap"><table><thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Unique</th><th>Summary / common values</th></tr></thead><tbody>{a.columns_detail.map(c=><tr key={c.name}><td><strong>{c.name}</strong></td><td><span className="type-pill">{c.dtype}</span></td><td><span className={c.missing?'missing-value':''}>{fmt(c.missing)} <small>({c.missing_pct}%)</small></span></td><td>{fmt(c.unique)}</td><td>{c.summary ? <span className="summary-text">Median {c.summary.median ?? '—'} · Min {c.summary.min ?? '—'} · Max {c.summary.max ?? '—'} · Mean {c.summary.mean ?? '—'}</span> : <div className="top-values">{(c.top_values||[]).slice(0,4).map(v=><span key={v.value}>{v.value}<b>{v.count}</b></span>)}</div>}</td></tr>)}</tbody></table></div><p className="table-note">The report includes up to 50 columns. The interactive view shows all columns.</p></section>}

            {activeTab==='clean' && <section className="clean-layout"><div className="clean-main"><span className="section-kicker">PREPROCESSING</span><h2>Clean with intention.</h2><p className="clean-intro">Choose how missing values and duplicates should be handled. These are practical defaults, not universal rules; review the resulting data before using it in a model.</p><div className="clean-option"><div><strong>Numerical missing values</strong><p>How should empty numeric cells be handled?</p></div><select value={numericImputation} onChange={e=>setNumericImputation(e.target.value)}><option value="median">Fill with median</option><option value="mean">Fill with mean</option><option value="zero">Fill with zero</option><option value="drop">Drop rows with missing values</option></select></div><div className="clean-option"><div><strong>Categorical missing values</strong><p>Choose how empty text and category cells are handled.</p></div><select value={categoricalImputation} onChange={e=>setCategoricalImputation(e.target.value)}><option value="mode">Fill with most common value</option><option value="constant">Fill with “Unknown”</option><option value="drop">Drop rows with missing values</option></select></div><label className="check-option"><input type="checkbox" checked={dropDuplicates} onChange={e=>setDropDuplicates(e.target.checked)}/><span><strong>Remove exact duplicate rows</strong><small>Identical rows are removed. Repeated transactions may still be legitimate, so verify first.</small></span></label><label className="check-option"><input type="checkbox" checked={capOutliers} onChange={e=>setCapOutliers(e.target.checked)}/><span><strong>Cap numerical outliers using the IQR rule</strong><small>Values beyond 1.5×IQR fences are capped. This may distort genuine extremes.</small></span></label><button className="button primary clean-submit" onClick={cleanData} disabled={cleaning}>{cleaning?<LoaderCircle size={16} className="spin"/>:<WandSparkles size={16}/>} Apply cleaning & generate report</button></div><aside className="clean-aside"><div className="aside-note"><ShieldCheck size={18}/><strong>Original file is preserved</strong><p>Cleaning writes a separate output. You can download the cleaned CSV and report without overwriting the source file.</p></div><div className="aside-note warm"><CircleAlert size={18}/><strong>Before you proceed</strong><p>Imputation changes data. For predictive modeling, fit learned transformations on training data only to avoid leakage.</p></div><button className="button outline full-width" onClick={()=>downloadFile(`/api/datasets/${dataset.id}/cleaned.csv`,'cleaned_dataset.csv').catch(e=>setError(e.message))}><ArrowDownToLine size={16}/> Download last cleaned CSV</button></aside></section>}
          </>}
          <footer className="content-footer"><span>INSIGHTFORGE <span className="footer-slash">/</span> DATA ANALYSIS WORKBENCH</span><span>Explore carefully. Explain clearly.</span></footer>
        </div>
      </main>
    </div>
  )
}

function Metric({label,value,note,icon,tone='default'}:{label:string;value:string;note:string;icon:ReactNode;tone?:string}) {
  return <article className="metric-card"><div className="metric-head"><span>{label}</span><span className={`metric-icon ${tone}`}>{icon}</span></div><div className="metric-value">{value}</div><p>{note}</p></article>
}


function ChartImage({url, alt}:{url:string;alt:string}) {
  const [src, setSrc] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let objectUrl = ''
    let active = true
    setFailed(false)
    fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then(response => {
        if (!response.ok) throw new Error('Chart could not be loaded')
        return response.blob()
      })
      .then(blob => {
        objectUrl = URL.createObjectURL(blob)
        if (active) setSrc(objectUrl)
      })
      .catch(() => { if (active) setFailed(true) })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [url])
  if (failed) return <div className="chart-load-error">Chart unavailable. Refresh the analysis to try again.</div>
  if (!src) return <div className="chart-loading">Loading chart…</div>
  return <img src={src} alt={alt} loading="lazy" />
}
