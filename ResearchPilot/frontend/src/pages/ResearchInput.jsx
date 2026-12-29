import { useState, useEffect, useCallback } from 'react';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router-dom';
import { UploadCloud, Loader2, Globe, Check, BookOpen, Cpu, RefreshCw, AlertTriangle } from 'lucide-react';
import api from '../services/api';

// Return current epoch timestamp in ms for supervisor duration tracking
const nowMs = () => Date.now();

const ACADEMIC_SOURCES = [
  {
    id: 'arxiv',
    name: 'arXiv',
    tag: 'Preprints',
    desc: 'AI, Machine Learning, Computer Science, Physics & Mathematics',
    badgeClass: 'bg-purple-500/20 text-purple-300 border-purple-500/40',
    borderActiveClass: 'border-purple-500 shadow-purple-500/10'
  },
  {
    id: 'pubmed',
    name: 'PubMed',
    tag: 'Biomedical & Clinical',
    desc: 'Medicine, Genetics, Healthcare & Life Sciences (NCBI)',
    badgeClass: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
    borderActiveClass: 'border-emerald-500 shadow-emerald-500/10'
  },
  {
    id: 'openalex',
    name: 'OpenAlex',
    tag: 'Universal (250M+ Papers)',
    desc: 'Comprehensive open index of global research across all scientific domains',
    badgeClass: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
    borderActiveClass: 'border-cyan-500 shadow-cyan-500/10'
  },
  {
    id: 'crossref',
    name: 'Crossref',
    tag: 'Peer-Reviewed Journals',
    desc: 'Official DOI registry (Nature, Science, IEEE, Elsevier, Springer)',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    borderActiveClass: 'border-amber-500 shadow-amber-500/10'
  }
];

// Render the drug discovery mission input form, source picker, and model selector
export default function ResearchInput() {
  const { register, handleSubmit, formState: { errors } } = useForm();
  const [loading, setLoading] = useState(false);
  const [files, setFiles] = useState([]);
  const [selectedSources, setSelectedSources] = useState(['arxiv', 'pubmed', 'openalex', 'crossref']);
  const [availableModels, setAvailableModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState('google_txgemma-9b-chat');
  const [modelsLoading, setModelsLoading] = useState(false);
  const [lmStudioReachable, setLmStudioReachable] = useState(true);
  const [irrelevantModal, setIrrelevantModal] = useState({ open: false, reason: '' });
  const navigate = useNavigate();

  // Populate available LM Studio models and preserve a valid selection
  const applyModelsResponse = useCallback((res) => {
    const models = res.data?.models || [];
    setAvailableModels(models);
    setLmStudioReachable(Boolean(res.data?.lm_studio_reachable));
    if (res.data?.active_model) {
      setSelectedModel(res.data.active_model);
    } else if (models.length > 0) {
      setSelectedModel(prev => (models.some(m => m.key === prev) ? prev : models[0].key));
    }
  }, []);

  // Fetch installed LM Studio models on demand via the Refresh button
  const fetchModels = useCallback(async () => {
    setModelsLoading(true);
    try {
      const res = await api.get('/models');
      applyModelsResponse(res);
    } catch (err) {
      console.error('Failed to fetch LM Studio models:', err);
      setLmStudioReachable(false);
    } finally {
      setModelsLoading(false);
    }
  }, [applyModelsResponse]);

  useEffect(() => {
    let cancelled = false;
    api.get('/models')
      .then((res) => {
        if (!cancelled) applyModelsResponse(res);
      })
      .catch((err) => {
        console.error('Failed to fetch LM Studio models:', err);
        if (!cancelled) setLmStudioReachable(false);
      });
    return () => { cancelled = true; };
  }, [applyModelsResponse]);

  // Toggle an academic literature source while keeping at least one active
  const toggleSource = (sourceId) => {
    setSelectedSources(prev => {
      if (prev.includes(sourceId)) {
        if (prev.length === 1) return prev; // Keep at least one selected
        return prev.filter(s => s !== sourceId);
      } else {
        return [...prev, sourceId];
      }
    });
  };

  // Select all academic sources or collapse back to arXiv only
  const toggleAllSources = () => {
    if (selectedSources.length === ACADEMIC_SOURCES.length) {
      setSelectedSources(['arxiv']);
    } else {
      setSelectedSources(ACADEMIC_SOURCES.map(s => s.id));
    }
  };

  // Upload inputs, validate domain via Supervisor, and navigate to TaskBoard if relevant
  const onSubmit = async (data) => {
    if (selectedSources.length === 0) {
      alert("Please select at least one academic literature source.");
      return;
    }

    setLoading(true);
    const submitStart = nowMs();
    try {
      // Step 1: Submit Research Parameters and Upload Files
      const formData = new FormData();
      formData.append('research_question', data.research_question);
      if (data.goals) formData.append('goals', data.goals);
      if (data.constraints) formData.append('constraints', data.constraints);
      formData.append('sources', JSON.stringify(selectedSources));
      
      Array.from(files).forEach(file => {
        formData.append('files', file);
      });

      const uploadRes = await api.post('/research/submit', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      // Step 2: Trigger Supervisor Agent to Generate Tasks
      const supervisorPayload = {
        research_question: uploadRes.data.research_question,
        goals: data.goals,
        constraints: data.constraints,
        sources: selectedSources,
        uploaded_files: uploadRes.data.uploaded_files,
        model: selectedModel
      };

      const supervisorRes = await api.post('/supervisor/tasks', supervisorPayload);
      const supervisorDurationMs = nowMs() - submitStart;

      if (supervisorRes.data?.is_relevant === false) {
        setIrrelevantModal({
          open: true,
          reason: supervisorRes.data?.rejection_reason || ''
        });
        return;
      }
      
      // Clear previous session cache so the new mission starts fresh
      sessionStorage.removeItem('researchpilot_taskboard_v1');

      // Step 3: Navigate to Task Board with state
      navigate('/tasks', {
        state: {
          workflow: supervisorRes.data,
          researchContext: supervisorPayload,
          supervisorDurationMs
        }
      });
    } catch (error) {
      console.error("Error submitting research:", error);
      alert("Failed to submit research or generate plan. Check console for details.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto">
      <div className="mb-8 text-center">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-semibold mb-3 uppercase tracking-wider">
          Pharmaceutical & Biomedical Intelligence
        </div>
        <h1 className="text-3xl font-bold mb-2">Drug Discovery Research Mission</h1>
        <p className="text-textSecondary">Specify your therapeutic targets, pharmacological goals, and academic literature databases to deploy autonomous AI agents.</p>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="card space-y-6">
        {/* Core Question */}
        <div>
          <label className="block text-sm font-medium mb-2">Drug Discovery Research Question *</label>
          <textarea 
            {...register("research_question", { required: "This is required" })}
            className="input-field min-h-[100px]"
            placeholder="What is your drug discovery research question? (e.g. Discovery of selective allosteric inhibitors for KRAS G12D in pancreatic cancer using molecular dynamics and generative AI)"
          />
          {errors.research_question && <span className="text-red-400 text-sm mt-1">{errors.research_question.message}</span>}
        </div>

        {/* Goals & Constraints */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <label className="block text-sm font-medium mb-2">Therapeutic Goals</label>
            <textarea 
              {...register("goals")}
              className="input-field min-h-[80px]"
              placeholder="E.g., Screen candidate ligands with Kd < 50nM, evaluate ADMET properties, identify novel bioactive chemical scaffolds..."
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-2">Pharmacological Constraints</label>
            <textarea 
              {...register("constraints")}
              className="input-field min-h-[80px]"
              placeholder="E.g., Obey Lipinski's Rule of 5, minimize wild-type off-target toxicity, focus on post-2022 literature..."
            />
          </div>
        </div>

        {/* Multi-Source Academic Database Selection Checkboxes */}
        <div className="space-y-3 pt-2">
          <div className="flex items-center justify-between">
            <label className="block text-sm font-semibold text-textPrimary flex items-center gap-2">
              <Globe className="w-4 h-4 text-primary" />
              Academic Literature Sources
              <span className="text-xs font-normal text-textSecondary">(Zero API Keys Required)</span>
            </label>
            <button
              type="button"
              onClick={toggleAllSources}
              className="text-xs text-primary hover:text-primaryHover font-medium transition-colors"
            >
              {selectedSources.length === ACADEMIC_SOURCES.length ? 'Select Only arXiv' : 'Select All Sources'}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {ACADEMIC_SOURCES.map((source) => {
              const isSelected = selectedSources.includes(source.id);
              return (
                <div
                  key={source.id}
                  onClick={() => toggleSource(source.id)}
                  className={`p-3.5 rounded-xl border transition-all duration-200 cursor-pointer flex items-start gap-3 select-none ${
                    isSelected
                      ? `bg-surface/90 ${source.borderActiveClass} shadow-md`
                      : 'bg-background/40 border-border opacity-70 hover:opacity-100 hover:border-border/80'
                  }`}
                >
                  <div
                    className={`mt-0.5 w-5 h-5 rounded-md flex items-center justify-center border transition-colors shrink-0 ${
                      isSelected
                        ? 'bg-primary border-primary text-white'
                        : 'border-border bg-surface'
                    }`}
                  >
                    {isSelected && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-sm text-white">{source.name}</span>
                      <span className={`text-[10px] px-2 py-0.5 rounded-full border ${source.badgeClass}`}>
                        {source.tag}
                      </span>
                    </div>
                    <p className="text-xs text-textSecondary leading-relaxed">
                      {source.desc}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
          <p className="text-[11px] text-textSecondary">
            The Literature Agent will fetch papers exclusively from your checked sources and synthesize the cross-database findings.
          </p>
        </div>

        {/* Local AI Model Selection (LM Studio) */}
        <div className="space-y-3 pt-2">
          <div className="flex items-center justify-between">
            <label className="block text-sm font-semibold text-textPrimary flex items-center gap-2">
              <Cpu className="w-4 h-4 text-primary" />
              Local AI Model (LM Studio)
              <span className="text-xs font-normal text-textSecondary">
                {lmStudioReachable ? '(Auto-eject & load for 6 GB VRAM)' : '(LM Studio offline — default list)'}
              </span>
            </label>
            <button
              type="button"
              onClick={fetchModels}
              disabled={modelsLoading}
              className="flex items-center gap-1 text-xs text-primary hover:text-primaryHover font-medium transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${modelsLoading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {availableModels.map((model) => {
              const isSelected = selectedModel === model.key;
              return (
                <div
                  key={model.key}
                  onClick={() => setSelectedModel(model.key)}
                  className={`p-3.5 rounded-xl border transition-all duration-200 cursor-pointer flex items-start gap-3 select-none ${
                    isSelected
                      ? 'bg-surface/90 border-primary shadow-md shadow-primary/10'
                      : 'bg-background/40 border-border opacity-75 hover:opacity-100 hover:border-border/80'
                  }`}
                >
                  <div
                    className={`mt-0.5 w-5 h-5 rounded-full flex items-center justify-center border transition-colors shrink-0 ${
                      isSelected ? 'bg-primary border-primary text-white' : 'border-border bg-surface'
                    }`}
                  >
                    {isSelected && <Check className="w-3 h-3 stroke-[3]" />}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 mb-1">
                      <span className="font-semibold text-sm text-white truncate">{model.display_name}</span>
                      {model.is_loaded && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full border bg-emerald-500/20 text-emerald-300 border-emerald-500/40">
                          Loaded
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-textSecondary">
                      {model.params_string && (
                        <span className="px-1.5 py-0.5 rounded bg-surface border border-border">{model.params_string}</span>
                      )}
                      {model.quantization && (
                        <span className="px-1.5 py-0.5 rounded bg-surface border border-border">{model.quantization}</span>
                      )}
                      {model.size_gb && (
                        <span className="px-1.5 py-0.5 rounded bg-surface border border-border">{model.size_gb} GB</span>
                      )}
                      <span className="px-1.5 py-0.5 rounded bg-surface border border-border">
                        {model.supports_thinking ? 'Thinking' : 'Direct Chat'}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          <p className="text-[11px] text-textSecondary">
            If your chosen model is not currently loaded, ResearchPilot automatically unloads the previous model from VRAM before loading it.
          </p>
        </div>

        {/* References Upload */}
        <div>
          <label className="block text-sm font-medium mb-2 flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-primary" />
            Upload Reference Papers (Optional: PDF, DOCX, TXT)
          </label>
          <div className="border-2 border-dashed border-border rounded-lg p-7 text-center hover:bg-surface/50 transition-colors">
            <input 
              type="file" 
              multiple 
              accept=".pdf,.doc,.docx,.txt"
              onChange={(e) => setFiles(e.target.files)} 
              className="hidden" 
              id="file-upload"
            />
            <label htmlFor="file-upload" className="cursor-pointer flex flex-col items-center">
              <UploadCloud className="w-9 h-9 text-primary mb-2.5" />
              <span className="text-sm text-textSecondary">Click to browse papers</span>
              {files.length > 0 && (
                <div className="mt-3 text-sm text-white font-medium">
                  {files.length} document{files.length > 1 ? 's' : ''} selected
                </div>
              )}
            </label>
          </div>
        </div>

        <button 
          type="submit" 
          disabled={loading}
          className="btn-primary w-full py-3.5 flex justify-center items-center text-lg mt-4 font-semibold"
        >
          {loading ? (
            <>
              <Loader2 className="animate-spin mr-2" />
              Planning Drug Discovery Mission...
            </>
          ) : (
            'Generate Drug Discovery Plan & Search Literature'
          )}
        </button>
      </form>

      {/* Off-Domain / Irrelevant Query Popup */}
      {irrelevantModal.open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="irrelevant-domain-title"
        >
          <div className="card max-w-md w-full bg-surface border border-amber-500/40 shadow-2xl space-y-5 animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-full bg-amber-500/15 border border-amber-500/30 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <h2 id="irrelevant-domain-title" className="text-lg font-bold text-white">
                  Outside Drug Discovery Domain
                </h2>
                <p className="text-sm text-textSecondary mt-1 leading-relaxed">
                  We don&apos;t generate plans for other domains — your research question is irrelevant to pharmaceutical or biomedical drug discovery.
                </p>
              </div>
            </div>

            {irrelevantModal.reason && (
              <div className="text-xs text-textSecondary bg-background/60 p-3 rounded-lg border border-border">
                <span className="font-semibold text-textPrimary">Reason: </span>
                {irrelevantModal.reason}
              </div>
            )}

            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setIrrelevantModal({ open: false, reason: '' })}
                className="btn-primary px-5 py-2.5 text-sm font-semibold"
              >
                Return to Input Page
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
