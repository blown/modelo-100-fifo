import React, { useState } from 'react';
import axios from 'axios';
import { Upload, FileText, Download, TrendingUp, AlertTriangle, Coins, Calendar } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const API_BASE = 'http://localhost:8000';

function App() {
  const [files, setFiles] = useState([]);
  const [isUploading, setIsUploading] = useState(false);
  const [report, setReport] = useState(null);
  const [year, setYear] = useState(2025);

  const handleFileChange = (e) => {
    setFiles(Array.from(e.target.files));
  };

  const uploadFiles = async () => {
    if (files.length === 0) return;
    setIsUploading(true);
    const formData = new FormData();
    files.forEach(f => formData.append('files', f));

    try {
      await axios.post(`${API_BASE}/upload`, formData);
      await fetchReport(year); // Await this to ensure report is set before ending loading
    } catch (error) {
      console.error("Error uploading:", error);
      alert("Error al subir los archivos");
    } finally {
      setIsUploading(false);
    }
  };

  const fetchReport = async (targetYear) => {
    const resp = await axios.get(`${API_BASE}/report/${targetYear}`);
    setReport(resp.data);
  };

  const downloadPDF = () => {
    window.open(`${API_BASE}/export/pdf/${year}`, '_blank');
  };

  return (
    <div className="container">
      <header className="fade-in">
        <h1>Antigravity Fiscal DeGiro</h1>
        <p>Tu informe fiscal para el Modelo 100 con exactitud FIFO garantizada.</p>
      </header>

      {!report ? (
        <motion.div 
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="glass upload-zone"
          onClick={() => document.getElementById('fileInput').click()}
        >
          <Upload size={48} className="text-primary mb-4" style={{ color: 'var(--primary)', marginBottom: '1rem' }} />
          <h3>Sube tus extractos de DeGiro</h3>
          <p className="text-muted">Arrastra archivos Transactions.csv y Account.csv aquí</p>
          <input 
            id="fileInput"
            type="file" 
            multiple 
            hidden 
            onChange={handleFileChange}
          />
          {files.length > 0 && (
            <div style={{ marginTop: '1.5rem' }}>
              <p>{files.length} archivos seleccionados</p>
              <button 
                className="btn-primary" 
                style={{ marginTop: '1rem' }}
                onClick={(e) => { e.stopPropagation(); uploadFiles(); }}
                disabled={isUploading}
              >
                {isUploading ? "Procesando..." : "Generar Informe"}
              </button>
            </div>
          )}
        </motion.div>
      ) : (
        <div className="fade-in">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
            <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
               <Calendar className="text-muted" />
               <select 
                value={year} 
                onChange={(e) => { setYear(e.target.value); fetchReport(e.target.value); }}
                style={{ background: 'var(--glass-bg)', color: 'white', border: '1px solid var(--border)', padding: '0.5rem', borderRadius: '8px' }}
               >
                 <option value={2025}>Año Fiscal 2025</option>
                 <option value={2026}>Año Fiscal 2026</option>
               </select>
            </div>
            <button className="btn-primary" onClick={downloadPDF} style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
              <Download size={18} /> Descargar PDF
            </button>
          </div>

          <div className="card-grid">
            <StatCard 
              label="Ganancia Total" 
              value={`${report.summary.total_gain.toFixed(2)} €`} 
              icon={<TrendingUp />} 
              trend="positive"
            />
            <StatCard 
              label="Pérdidas Imputables" 
              value={`${report.summary.total_loss_imputable.toFixed(2)} €`} 
              icon={<TrendingUp style={{transform: "scaleY(-1)"}} />} 
              trend="negative"
            />
             <StatCard 
              label="Pérdidas Bloqueadas" 
              value={`${report.summary.total_loss_blocked.toFixed(2)} €`} 
              icon={<AlertTriangle />} 
              trend="negative"
            />
            <StatCard 
              label="Dividendos Brutos" 
              value={`${report.summary.total_dividends_gross.toFixed(2)} €`} 
              icon={<Coins />} 
            />
          </div>

          <section className="glass" style={{ padding: '1.5rem', overflowX: 'auto' }}>
            <h3 style={{ marginBottom: '1.5rem' }}>Detalle de Operaciones (Agrupado por ISIN - Modelo 100)</h3>
            <table>
              <thead>
                <tr>
                  <th>Producto</th>
                  <th>Ganancia (€)</th>
                  <th>Pérdida Imputable (€)</th>
                  <th>Pérdida Desbloqueada (€)</th>
                  <th>Pérdida Bloqueada (€)</th>
                </tr>
              </thead>
              <tbody>
                {report.sales.map((sale, i) => (
                  <tr key={i}>
                    <td><strong>{sale.isin}</strong><br/><small className="text-muted">{sale.product}</small></td>
                    <td className="positive">
                      {sale.gain > 0 ? `${sale.gain.toFixed(2)} €` : '-'}
                    </td>
                    <td className="negative">
                      {sale.loss_imputable < 0 ? `${sale.loss_imputable.toFixed(2)} €` : '-'}
                    </td>
                    <td className="negative">
                      {sale.loss_unblocked < 0 ? `${sale.loss_unblocked.toFixed(2)} €` : '-'}
                    </td>
                    <td>
                      {sale.loss_blocked < 0 ? (
                        <span className="badge badge-warning">{sale.loss_blocked.toFixed(2)} €</span>
                      ) : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          
          <button 
            onClick={() => setReport(null)} 
            style={{ marginTop: '2rem', background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
          >
            ← Subir otros archivos
          </button>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, icon, trend }) {
  return (
    <motion.div 
      whileHover={{ translateY: -5 }}
      className="glass stat-card"
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '1rem' }}>
        <span className="label">{label}</span>
        <span className="text-muted">{icon}</span>
      </div>
      <span className={`value ${trend || ''}`}>{value}</span>
    </motion.div>
  );
}

export default App;
