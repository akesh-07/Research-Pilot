import { useLocation, Link } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { 
  ArrowLeft, 
  ListChecks, 
  Play, 
  CheckCircle2, 
  Clock, 
  Loader2, 
  BookOpen, 
  ExternalLink, 
  Sparkles, 
  FileText, 
  Globe, 
  Calendar, 
  Users,
  Lightbulb,
  GitMerge,
  AlertTriangle,
  FlaskConical,
  Target,
  ShieldCheck,
  ThumbsUp,
  ThumbsDown,
  Scale,
  Wrench,
  Award,
  ClipboardCheck,
  Compass,
  Download,
  Layers,
  ArrowRightCircle,
  Zap,
  Timer,
  Cpu
} from 'lucide-react';
import api from '../services/api';

const STORAGE_KEY = 'researchpilot_taskboard_v1';
// Return current epoch timestamp in ms for stage timing metrics
const getNowMs = () => Date.now();

// Restore persisted TaskBoard state unless a newer mission was passed via router state
function loadStoredSession(incomingWorkflow, incomingContext) {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed?.workflow) return null;
    // If navigated with a different incoming mission, ignore stale storage
    if (
      incomingWorkflow &&
      (parsed.workflow.workflow_name !== incomingWorkflow.workflow_name ||
        parsed.researchContext?.research_question !== incomingContext?.research_question)
    ) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

// Format millisecond durations into readable seconds or minutes
function formatDuration(ms) {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return null;
  const totalSeconds = Math.max(0, ms / 1000);
  if (totalSeconds < 60) {
    return `${totalSeconds.toFixed(1)}s`;
  }
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = (totalSeconds % 60).toFixed(1);
  return `${minutes}m ${seconds}s`;
}

// Map a supervisor agent name to its corresponding result tab ID
function getTabForAgent(agentName = '') {
  if (agentName.includes('Literature')) return 'literature';
  if (agentName.includes('Hypothesis')) return 'hypothesis';
  if (agentName.includes('Critic')) return 'critic';
  if (agentName.includes('Refinement') || agentName.includes('Planner') || agentName.includes('Compilation')) {
    return 'planner';
  }
  return 'pipeline';
}

// Orchestrate and display the multi-agent drug discovery pipeline stages
export default function TaskBoard() {
  const location = useLocation();
  const navWorkflow = location.state?.workflow;
  const navContext = location.state?.researchContext;
  const navSupervisorDurationMs = location.state?.supervisorDurationMs ?? null;

  const [storedSession] = useState(() => loadStoredSession(navWorkflow, navContext));
  const initialWorkflow = navWorkflow || storedSession?.workflow || null;
  const researchContext = navContext || storedSession?.researchContext || null;
  const supervisorDurationMs = navSupervisorDurationMs ?? storedSession?.supervisorDurationMs ?? null;

  const [activeTab, setActiveTab] = useState(() => storedSession?.activeTab || 'pipeline');
  const [tasks, setTasks] = useState(() => {
    if (storedSession?.tasks?.length) {
      return storedSession.tasks;
    }
    if (!initialWorkflow?.agent_tasks) return [];
    return initialWorkflow.agent_tasks.map((t, idx) => ({
      ...t,
      id: `task-${idx}`,
      status: 'pending', // 'pending', 'in-progress', 'completed'
      step: idx + 1,
      startedAt: null,
      durationMs: null
    }));
  });
  const [isExecuting, setIsExecuting] = useState(false);
  const [fastMode, setFastMode] = useState(() => storedSession?.fastMode ?? true);
  const [pipelineStartedAt, setPipelineStartedAt] = useState(null);
  const [pipelineDurationMs, setPipelineDurationMs] = useState(() => storedSession?.pipelineDurationMs ?? null);
  const [nowMs, setNowMs] = useState(() => getNowMs());
  const [literatureResults, setLiteratureResults] = useState(() => storedSession?.literatureResults ?? null);
  const [hypothesisResults, setHypothesisResults] = useState(() => storedSession?.hypothesisResults ?? null);
  const [criticResults, setCriticResults] = useState(() => storedSession?.criticResults ?? null);
  const [plannerResults, setPlannerResults] = useState(() => storedSession?.plannerResults ?? null);

  useEffect(() => {
    if (!isExecuting) return;
    const interval = setInterval(() => {
      setNowMs(getNowMs());
    }, 200);
    return () => clearInterval(interval);
  }, [isExecuting]);

  useEffect(() => {
    if (!initialWorkflow) return;
    try {
      const payload = {
        workflow: initialWorkflow,
        researchContext,
        supervisorDurationMs,
        activeTab,
        tasks: tasks.map(t => ({
          ...t,
          // Avoid leaving stale spinners if page refreshes mid-run
          status: !isExecuting && t.status === 'in-progress' ? 'pending' : t.status
        })),
        fastMode,
        pipelineDurationMs,
        literatureResults,
        hypothesisResults,
        criticResults,
        plannerResults
      };
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore storage quota errors
    }
  }, [
    initialWorkflow,
    researchContext,
    supervisorDurationMs,
    activeTab,
    tasks,
    fastMode,
    pipelineDurationMs,
    literatureResults,
    hypothesisResults,
    criticResults,
    plannerResults,
    isExecuting
  ]);

  if (!initialWorkflow || initialWorkflow.is_relevant === false) {
    return (
      <div className="text-center py-20">
        {initialWorkflow?.is_relevant === false ? (
          <div className="card max-w-md mx-auto bg-surface border border-amber-500/40 space-y-4 text-left">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-full bg-amber-500/15 border border-amber-500/30 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-white">Outside Drug Discovery Domain</h2>
                <p className="text-sm text-textSecondary mt-1 leading-relaxed">
                  We don&apos;t generate plans for other domains — your research question is irrelevant to pharmaceutical or biomedical drug discovery.
                </p>
              </div>
            </div>
            {initialWorkflow.rejection_reason && (
              <div className="text-xs text-textSecondary bg-background/60 p-3 rounded-lg border border-border">
                <span className="font-semibold text-textPrimary">Reason: </span>
                {initialWorkflow.rejection_reason}
              </div>
            )}
            <div className="flex justify-end">
              <Link to="/" className="btn-primary px-5 py-2.5 text-sm font-semibold">
                Return to Input Page
              </Link>
            </div>
          </div>
        ) : (
          <>
            <h2 className="text-2xl font-bold mb-4">No Active Workflow</h2>
            <p className="text-textSecondary mb-6">Start a new drug discovery mission to generate tasks.</p>
            <Link to="/" className="btn-primary">Go to Drug Discovery Input</Link>
          </>
        )}
      </div>
    );
  }

  // Execute Literature, Hypothesis, Critic, and Planner stages sequentially
  const startResearch = async () => {
    const pipelineStart = getNowMs();
    setPipelineStartedAt(pipelineStart);
    setPipelineDurationMs(null);
    setNowMs(pipelineStart);
    setIsExecuting(true);
    
    // Find literature task
    const litTaskIndex = tasks.findIndex(t => t.agent === "Literature Search Agent" || t.agent.includes("Literature"));
    let litData = literatureResults;
    let litSucceeded = litTaskIndex === -1 || tasks[litTaskIndex]?.status === 'completed';

    if (litTaskIndex !== -1 && tasks[litTaskIndex]?.status !== 'completed') {
      const litStart = getNowMs();
      setTasks(prev => prev.map((t, i) => i === litTaskIndex ? { ...t, status: 'in-progress', startedAt: litStart, durationMs: null } : t));
      
      try {
        const response = await api.post('/literature/summarize', researchContext);
        litData = response.data;
        setLiteratureResults(litData);
        litSucceeded = true;
        const litDuration = getNowMs() - litStart;
        
        setTasks(prev => prev.map((t, i) => i === litTaskIndex ? { ...t, status: 'completed', durationMs: litDuration } : t));
      } catch (error) {
        console.error("Literature Agent failed:", error);
        alert("Failed to execute Literature Agent.");
        setTasks(prev => prev.map((t, i) => i === litTaskIndex ? { ...t, status: 'pending', startedAt: null } : t));
      }
    }

    // Run Hypothesis Generator Agent next if Literature stage succeeded
    const hypTaskIndex = tasks.findIndex(t => t.agent === "Hypothesis Generator Agent" || t.agent.includes("Hypothesis"));
    let hypData = hypothesisResults;
    let hypSucceeded = hypTaskIndex === -1 || tasks[hypTaskIndex]?.status === 'completed';
    const combinedSummaries = litData?.summaries || [
      ...(litData?.uploaded_summaries || []),
      ...(litData?.discovered_papers || [])
    ];

    if (litSucceeded && hypTaskIndex !== -1 && tasks[hypTaskIndex]?.status !== 'completed') {
      const hypStart = getNowMs();
      setTasks(prev => prev.map((t, i) => i === hypTaskIndex ? { ...t, status: 'in-progress', startedAt: hypStart, durationMs: null } : t));

      try {
        const hypPayload = {
          research_question: researchContext?.research_question || '',
          goals: researchContext?.goals || null,
          constraints: researchContext?.constraints || null,
          supervisor_task: tasks[hypTaskIndex]?.task || null,
          literature_summaries: combinedSummaries,
          literature_synthesis: litData?.synthesis || '',
          num_hypotheses: 4,
          fast_mode: fastMode,
          model: researchContext?.model || null
        };
        const hypResponse = await api.post('/hypothesis/generate', hypPayload);
        hypData = hypResponse.data;
        setHypothesisResults(hypData);
        hypSucceeded = true;
        const hypDuration = getNowMs() - hypStart;
        setTasks(prev => prev.map((t, i) => i === hypTaskIndex ? { ...t, status: 'completed', durationMs: hypDuration } : t));
      } catch (error) {
        console.error("Hypothesis Generator Agent failed:", error);
        alert("Failed to execute Hypothesis Generator Agent.");
        setTasks(prev => prev.map((t, i) => i === hypTaskIndex ? { ...t, status: 'pending', startedAt: null } : t));
      }
    }

    // Run Critic & Evidence Agent next if Hypothesis stage succeeded
    const criticTaskIndex = tasks.findIndex(t => t.agent === "Critic & Evidence Agent" || t.agent.includes("Critic"));
    let criticData = criticResults;
    let criticSucceeded = criticTaskIndex === -1 || tasks[criticTaskIndex]?.status === 'completed';

    if (hypSucceeded && criticTaskIndex !== -1 && tasks[criticTaskIndex]?.status !== 'completed') {
      const criticStart = getNowMs();
      setTasks(prev => prev.map((t, i) => i === criticTaskIndex ? { ...t, status: 'in-progress', startedAt: criticStart, durationMs: null } : t));

      try {
        const criticPayload = {
          research_question: researchContext?.research_question || '',
          goals: researchContext?.goals || null,
          constraints: researchContext?.constraints || null,
          supervisor_task: tasks[criticTaskIndex]?.task || null,
          hypotheses: hypData?.hypotheses || [],
          research_gaps: hypData?.research_gaps || [],
          literature_summaries: combinedSummaries,
          literature_synthesis: litData?.synthesis || '',
          fast_mode: fastMode,
          model: researchContext?.model || null
        };
        const criticResponse = await api.post('/critic/evaluate', criticPayload);
        criticData = criticResponse.data;
        setCriticResults(criticData);
        criticSucceeded = true;
        const criticDuration = getNowMs() - criticStart;
        setTasks(prev => prev.map((t, i) => i === criticTaskIndex ? { ...t, status: 'completed', durationMs: criticDuration } : t));
      } catch (error) {
        console.error("Critic & Evidence Agent failed:", error);
        alert("Failed to execute Critic & Evidence Agent.");
        setTasks(prev => prev.map((t, i) => i === criticTaskIndex ? { ...t, status: 'pending', startedAt: null } : t));
      }
    }

    // Run Refinement & Research Planner Agent (+ Research Plan Compilation) next if Critic stage succeeded
    const plannerTaskIndex = tasks.findIndex(
      t => t.agent === "Refinement & Research Planner Agent" || t.agent.includes("Refinement")
    );
    const compileTaskIndex = tasks.findIndex(
      t => t.agent === "Research Plan Compilation" || t.agent.includes("Compilation")
    );

    if (criticSucceeded && plannerTaskIndex !== -1 && tasks[plannerTaskIndex]?.status !== 'completed') {
      const plannerStart = getNowMs();
      setTasks(prev => prev.map((t, i) => i === plannerTaskIndex ? { ...t, status: 'in-progress', startedAt: plannerStart, durationMs: null } : t));

      try {
        const plannerPayload = {
          research_question: researchContext?.research_question || '',
          goals: researchContext?.goals || null,
          constraints: researchContext?.constraints || null,
          supervisor_task: tasks[plannerTaskIndex]?.task || null,
          compilation_task: compileTaskIndex !== -1 ? tasks[compileTaskIndex]?.task : null,
          hypotheses: hypData?.hypotheses || [],
          critiques: criticData?.critiques || [],
          top_recommended_hypothesis_id: criticData?.top_recommended_hypothesis_id || null,
          literature_summaries: combinedSummaries,
          literature_synthesis: litData?.synthesis || '',
          fast_mode: fastMode,
          model: researchContext?.model || null
        };
        const plannerResponse = await api.post('/planner/refine-and-plan', plannerPayload);
        const plannerDuration = getNowMs() - plannerStart;
        setPlannerResults(plannerResponse.data);

        setTasks(prev => prev.map((t, i) => {
          if (i === plannerTaskIndex) {
            return { ...t, status: 'completed', durationMs: plannerDuration };
          }
          // Stage 7 compilation runs inside the Planner call, so mark it complete with 0ms
          if (compileTaskIndex !== -1 && i === compileTaskIndex) {
            return { ...t, status: 'completed', durationMs: 0 };
          }
          return t;
        }));
      } catch (error) {
        console.error("Refinement & Research Planner Agent failed:", error);
        alert("Failed to execute Refinement & Research Planner Agent.");
        setTasks(prev => prev.map((t, i) => i === plannerTaskIndex ? { ...t, status: 'pending', startedAt: null } : t));
      }
    }
    
    setPipelineDurationMs(getNowMs() - pipelineStart);
    setIsExecuting(false);
  };

  // Export the compiled research plan and refined hypotheses as a Markdown file
  const downloadResearchPlanMarkdown = () => {
    if (!plannerResults?.research_plan) return;
    const plan = plannerResults.research_plan;
    const lines = [
      `# ${plan.plan_title}`,
      '',
      `**Research Question:** ${plannerResults.research_question}`,
      plan.timeline_summary ? `**Timeline Summary:** ${plan.timeline_summary}` : '',
      '',
      `## Objective`,
      plan.objective,
      '',
      `## Primary Refined Hypothesis`,
      plan.primary_hypothesis,
      '',
      ...(plannerResults.refined_hypotheses?.length
        ? [
            `## Refined Hypotheses`,
            ...plannerResults.refined_hypotheses.flatMap(rh => [
              `### ${rh.hypothesis_id}: ${rh.refined_title}${rh.is_primary_refined ? ' (Primary)' : ''}`,
              `- **Statement:** ${rh.refined_statement}`,
              `- **Rationale:** ${rh.refinement_rationale}`,
              ...(rh.critic_feedback_addressed?.length ? [`- **Critic Feedback Addressed:** ${rh.critic_feedback_addressed.join('; ')}`] : []),
              ''
            ])
          ]
        : []),
      `## Methodology Phases`,
      ...(plan.methodology_phases || []).flatMap(ph => [
        `### ${ph.phase_id}: ${ph.phase_name} (${ph.timeline})`,
        ...(ph.methods?.length ? [`- **Methods:** ${ph.methods.join('; ')}`] : []),
        ...(ph.assays_or_tools?.length ? [`- **Tools / Assays:** ${ph.assays_or_tools.join('; ')}`] : []),
        ...(ph.deliverables?.length ? [`- **Deliverables:** ${ph.deliverables.join('; ')}`] : []),
        ...(ph.success_criteria ? [`- **Success Criteria:** ${ph.success_criteria}`] : []),
        ''
      ]),
      ...(plan.required_resources?.length ? [`## Required Resources`, ...plan.required_resources.map(r => `- ${r}`), ''] : []),
      ...(plan.expected_results?.length ? [`## Expected Results`, ...plan.expected_results.map(r => `- ${r}`), ''] : []),
      `## Interpretation & Go/No-Go Criteria`,
      plan.interpretation_guide,
      '',
      ...(plan.next_steps?.length ? [`## Next Steps`, ...plan.next_steps.map((s, i) => `${i + 1}. ${s}`), ''] : []),
      ...(plan.risk_mitigations?.length ? [`## Risk Mitigations`, ...plan.risk_mitigations.map(m => `- ${m}`), ''] : [])
    ].filter(line => line !== undefined);

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ResearchPilot_Plan.md';
    a.click();
    URL.revokeObjectURL(url);
  };

  // Helper getters to handle both new schema and legacy array formats
  const uploadedPapers = literatureResults?.uploaded_summaries || 
    (Array.isArray(literatureResults?.summaries) 
      ? literatureResults.summaries.filter(p => p.source_type === 'uploaded') 
      : (Array.isArray(literatureResults) ? literatureResults.filter(p => p.source_type !== 'web_discovered') : []));

  const discoveredPapers = literatureResults?.discovered_papers || 
    (Array.isArray(literatureResults?.summaries) 
      ? literatureResults.summaries.filter(p => p.source_type === 'web_discovered') 
      : (Array.isArray(literatureResults) ? literatureResults.filter(p => p.source_type === 'web_discovered') : []));

  const synthesis = literatureResults?.synthesis || "";
  const hasResults = uploadedPapers.length > 0 || discoveredPapers.length > 0 || !!synthesis;

  const activePipelineMs = isExecuting && pipelineStartedAt !== null
    ? nowMs - pipelineStartedAt
    : pipelineDurationMs;
  const totalEndToEndMs =
    activePipelineMs !== null
      ? activePipelineMs + (supervisorDurationMs || 0)
      : supervisorDurationMs;

  const litTask = tasks.find(t => t.agent.includes('Literature'));
  const hypTask = tasks.find(t => t.agent.includes('Hypothesis'));
  const criticTask = tasks.find(t => t.agent.includes('Critic'));
  const plannerTask = tasks.find(t => t.agent.includes('Refinement') || t.agent.includes('Planner'));

  const tabs = [
    {
      id: 'pipeline',
      label: 'Pipeline Overview',
      icon: ListChecks,
      status: tasks.every(t => t.status === 'completed')
        ? 'completed'
        : isExecuting
        ? 'in-progress'
        : 'pending',
      durationMs: activePipelineMs,
      hasData: tasks.length > 0
    },
    {
      id: 'literature',
      label: '1. Literature',
      icon: BookOpen,
      status: litTask?.status || (literatureResults ? 'completed' : 'pending'),
      durationMs:
        litTask?.status === 'in-progress' && litTask?.startedAt !== null
          ? nowMs - litTask.startedAt
          : litTask?.durationMs ?? null,
      hasData: !!literatureResults
    },
    {
      id: 'hypothesis',
      label: '2. Hypotheses',
      icon: Lightbulb,
      status: hypTask?.status || (hypothesisResults ? 'completed' : 'pending'),
      durationMs:
        hypTask?.status === 'in-progress' && hypTask?.startedAt !== null
          ? nowMs - hypTask.startedAt
          : hypTask?.durationMs ?? null,
      hasData: !!hypothesisResults
    },
    {
      id: 'critic',
      label: '3. Critic & Evidence',
      icon: ShieldCheck,
      status: criticTask?.status || (criticResults ? 'completed' : 'pending'),
      durationMs:
        criticTask?.status === 'in-progress' && criticTask?.startedAt !== null
          ? nowMs - criticTask.startedAt
          : criticTask?.durationMs ?? null,
      hasData: !!criticResults
    },
    {
      id: 'planner',
      label: '4. Refinement & Plan',
      icon: ClipboardCheck,
      status: plannerTask?.status || (plannerResults ? 'completed' : 'pending'),
      durationMs:
        plannerTask?.status === 'in-progress' && plannerTask?.startedAt !== null
          ? nowMs - plannerTask.startedAt
          : plannerTask?.durationMs ?? null,
      hasData: !!plannerResults
    }
  ];

  return (
    <div className="max-w-[1200px] mx-auto w-full">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
        <div className="flex items-center gap-4">
          <Link to="/" className="p-2 hover:bg-surface rounded-lg transition-colors border border-transparent hover:border-border">
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <div>
            <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-primary to-purple-400">
              {initialWorkflow.workflow_name}
            </h1>
            <p className="text-textSecondary text-sm flex flex-wrap items-center gap-2 mt-1">
              <ListChecks className="w-4 h-4" /> {initialWorkflow.agent_tasks.length} tasks in pipeline
              {researchContext?.model && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-surface border border-border text-xs font-mono text-primary">
                  <Cpu className="w-3 h-3" /> {researchContext.model}
                </span>
              )}
            </p>
          </div>
        </div>
        
        <div className="flex flex-wrap items-center gap-3">
          <label
            title="Skips hidden Qwen3 <think> tokens on Hypothesis, Critic & Planner for faster runs on local GPUs. Supervisor & Literature always run in fast mode."
            className={`flex items-center gap-2 px-3.5 py-2.5 rounded-lg border text-sm font-medium cursor-pointer select-none transition-colors ${
              fastMode
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                : 'bg-surface border-border text-textSecondary hover:text-textPrimary'
            } ${isExecuting ? 'opacity-60 pointer-events-none' : ''}`}
          >
            <input
              type="checkbox"
              checked={fastMode}
              onChange={(e) => setFastMode(e.target.checked)}
              disabled={isExecuting}
              className="sr-only"
            />
            <Zap className={`w-4 h-4 ${fastMode ? 'text-amber-400 fill-amber-400/30' : 'text-textSecondary'}`} />
            <span>{fastMode ? 'Fast Mode (No <think>)' : 'Deep Thinking Mode'}</span>
          </label>

          <button 
            onClick={startResearch} 
            disabled={isExecuting || tasks.every(t => t.status === 'completed')}
            className="btn-primary flex items-center gap-2 py-3 px-6 text-lg font-bold shadow-lg shadow-primary/20"
          >
            {isExecuting ? <Loader2 className="w-5 h-5 animate-spin" /> : <Play className="w-5 h-5 fill-current" />}
            {isExecuting ? "Executing Pipeline..." : "Execute Drug Discovery Pipeline"}
          </button>
        </div>
      </div>

      {/* Overall & Per-Stage Execution Timing Bar */}
      {(supervisorDurationMs !== null || activePipelineMs !== null) && (
        <div className="card bg-surface/70 border border-border/90 mb-6 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Timer className={`w-4 h-4 ${isExecuting ? 'text-blue-400 animate-pulse' : 'text-emerald-400'}`} />
              <span>Execution Timings</span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 text-xs">
              {supervisorDurationMs !== null && (
                <span className="px-2.5 py-1 rounded-md bg-background/70 border border-border text-textSecondary">
                  Supervisor: <strong className="text-white font-mono">{formatDuration(supervisorDurationMs)}</strong>
                </span>
              )}
              {activePipelineMs !== null && (
                <span className={`px-2.5 py-1 rounded-md border font-medium ${
                  isExecuting
                    ? 'bg-blue-500/15 border-blue-500/40 text-blue-300'
                    : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                }`}>
                  Pipeline Execution: <strong className="font-mono">{formatDuration(activePipelineMs)}</strong>
                </span>
              )}
              {totalEndToEndMs !== null && activePipelineMs !== null && (
                <span className="px-2.5 py-1 rounded-md bg-primary/15 border border-primary/40 text-primary font-semibold">
                  Full End-to-End: <strong className="font-mono">{formatDuration(totalEndToEndMs)}</strong>
                </span>
              )}
            </div>
          </div>

          {tasks.some(t => t.durationMs !== null || t.status === 'in-progress') && (
            <div className="flex flex-wrap items-center gap-2 mt-3 pt-3 border-t border-border/60 text-xs">
              {tasks.map(t => {
                const stageMs =
                  t.status === 'in-progress' && t.startedAt !== null
                    ? nowMs - t.startedAt
                    : t.durationMs;
                if (stageMs === null) return null;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setActiveTab(getTabForAgent(t.agent))}
                    className={`px-2.5 py-1 rounded border font-mono transition-colors hover:border-primary/60 ${
                      t.status === 'in-progress'
                        ? 'bg-blue-500/10 border-blue-500/30 text-blue-300'
                        : 'bg-background/50 border-border/70 text-textSecondary'
                    }`}
                  >
                    {t.agent}:{' '}
                    <span className="text-white font-semibold">
                      {t.agent === 'Research Plan Compilation' && stageMs === 0
                        ? 'Included'
                        : formatDuration(stageMs)}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Stage Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3 mb-8">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold border transition-all duration-200 ${
                isActive
                  ? 'bg-primary/20 border-primary text-white shadow-lg shadow-primary/15'
                  : 'bg-surface/60 border-border text-textSecondary hover:text-white hover:border-border/80'
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? 'text-primary' : 'text-textSecondary'}`} />
              <span>{tab.label}</span>
              {tab.status === 'in-progress' && <Loader2 className="w-3.5 h-3.5 text-blue-400 animate-spin" />}
              {tab.status === 'completed' && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
              {tab.durationMs !== null && tab.durationMs !== undefined && (
                <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-background/70 border border-border/70 text-textSecondary">
                  {formatDuration(tab.durationMs)}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Tab 0: Pipeline Overview */}
      <div className={activeTab === 'pipeline' ? 'block' : 'hidden'}>
        <div className="grid grid-cols-1 gap-4 mb-12">
          {tasks.map((taskItem) => {
            const cardMs =
              taskItem.status === 'in-progress' && taskItem.startedAt !== null
                ? nowMs - taskItem.startedAt
                : taskItem.durationMs;
            const targetTab = getTabForAgent(taskItem.agent);

            return (
              <div 
                key={taskItem.id} 
                onClick={() => targetTab !== 'pipeline' && setActiveTab(targetTab)}
                className={`card flex items-start gap-4 transition-all duration-300 border-2 ${
                  targetTab !== 'pipeline' ? 'cursor-pointer hover:border-primary/50' : ''
                } ${
                  taskItem.status === 'in-progress' ? 'border-blue-500 shadow-lg shadow-blue-500/10' : 
                  taskItem.status === 'completed' ? 'border-green-500/30' : 'border-border'
                }`}
              >
                <div className="mt-1">
                  {taskItem.status === 'completed' && <CheckCircle2 className="w-6 h-6 text-green-400" />}
                  {taskItem.status === 'in-progress' && <Loader2 className="w-6 h-6 text-blue-400 animate-spin" />}
                  {taskItem.status === 'pending' && <Clock className="w-6 h-6 text-textSecondary" />}
                </div>
                
                <div className="flex-1">
                  <div className="flex flex-wrap justify-between items-start gap-2 mb-2">
                    <span className="text-sm font-bold px-3 py-1 rounded-md bg-primary/20 text-primary">
                      {taskItem.agent}
                    </span>
                    <div className="flex items-center gap-2">
                      {cardMs !== null && (
                        <span className={`inline-flex items-center gap-1 text-xs font-mono px-2.5 py-0.5 rounded border ${
                          taskItem.status === 'in-progress'
                            ? 'bg-blue-500/15 border-blue-500/40 text-blue-300'
                            : 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                        }`}>
                          <Timer className="w-3 h-3" />
                          {taskItem.agent === 'Research Plan Compilation' && cardMs === 0
                            ? 'Compiled with Planner'
                            : formatDuration(cardMs)}
                        </span>
                      )}
                      {taskItem.status === 'completed' && targetTab !== 'pipeline' && (
                        <span className="text-xs font-semibold text-primary">
                          View Tab →
                        </span>
                      )}
                      <span className="text-xs font-bold text-textSecondary">
                        Step {taskItem.step}
                      </span>
                    </div>
                  </div>
                  <p className="text-textSecondary">{taskItem.task}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Tab 1: Literature Agent Results Section */}
      <div className={activeTab === 'literature' ? 'block' : 'hidden'}>
        {!literatureResults ? (
          <div className="card bg-surface/50 border border-border text-center py-14 mb-12">
            {litTask?.status === 'in-progress' ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
                <p className="text-white font-semibold">Running Literature Search Agent...</p>
                <p className="text-xs text-textSecondary">Retrieving and summarizing academic papers across selected databases.</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2">
                <BookOpen className="w-8 h-8 text-textSecondary" />
                <p className="text-white font-semibold">Literature Search Not Executed Yet</p>
                <p className="text-xs text-textSecondary">Click &ldquo;Execute Drug Discovery Pipeline&rdquo; above to run this stage.</p>
              </div>
            )}
          </div>
        ) : (
        <div className="mb-12 animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
          <div className="flex items-center justify-between border-b border-border pb-4">
            <h2 className="text-2xl font-bold flex items-center gap-3">
              <BookOpen className="w-7 h-7 text-primary" />
              Drug Discovery Literature Analysis & Synthesis
            </h2>
            <span className="text-xs px-3 py-1 bg-surface border border-border text-textSecondary rounded-full">
              {uploadedPapers.length} Uploaded • {discoveredPapers.length} Discovered on Web
            </span>
          </div>

          {!hasResults ? (
            <div className="card bg-surface/50 border border-border text-center py-10">
              <p className="text-textSecondary">No literature was retrieved or analyzed for this query.</p>
            </div>
          ) : (
            <>
              {/* Synthesis & Scientific Landscape Card */}
              {synthesis && (
                <div className="card bg-gradient-to-br from-surface to-surface/80 border border-primary/40 relative overflow-hidden shadow-xl shadow-primary/5">
                  <div className="absolute top-0 left-0 w-1.5 h-full bg-gradient-to-b from-primary via-purple-500 to-indigo-500" />
                  <div className="ml-2">
                    <div className="flex items-center gap-2 text-primary font-bold text-sm uppercase tracking-wider mb-2">
                      <Sparkles className="w-4 h-4" />
                      Scientific Landscape & Synthesis
                    </div>
                    <p className="text-textPrimary text-base leading-relaxed bg-background/60 p-5 rounded-lg border border-border/80">
                      {synthesis}
                    </p>
                  </div>
                </div>
              )}

              {/* Uploaded Papers Section */}
              {uploadedPapers.length > 0 && (
                <div className="space-y-4">
                  <div className="flex items-center gap-2">
                    <FileText className="w-5 h-5 text-emerald-400" />
                    <h3 className="text-xl font-bold text-textPrimary">Uploaded Research Papers</h3>
                    <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                      {uploadedPapers.length} Document{uploadedPapers.length > 1 ? 's' : ''}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-6">
                    {uploadedPapers.map((result, idx) => (
                      <div key={idx} className="card bg-surface/60 border border-emerald-500/20 relative overflow-hidden">
                        <div className="absolute top-0 left-0 w-1 h-full bg-emerald-500" />
                        <div className="ml-2">
                          <div className="flex items-center justify-between mb-3">
                            <h4 className="text-lg font-bold text-white">{result.title || result.filename}</h4>
                            <span className="text-xs px-2.5 py-1 rounded-md bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 font-medium">
                              Uploaded File
                            </span>
                          </div>

                          <div className="mb-4">
                            <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">Summary</span>
                            <p className="text-textPrimary text-sm leading-relaxed bg-background/50 p-4 rounded-lg border border-border">
                              {result.summary}
                            </p>
                          </div>

                          {result.important_points?.length > 0 && (
                            <div>
                              <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-2">Key Extracted Points</span>
                              <ul className="space-y-2">
                                {result.important_points.map((point, i) => (
                                  <li key={i} className="flex items-start gap-2.5 bg-background/40 p-3 rounded-lg border border-border/60 text-sm">
                                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                                    <span className="text-textPrimary">{point}</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Web Discovered Papers Section (Multi-Source) */}
              {discoveredPapers.length > 0 && (
                <div className="space-y-4 pt-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Globe className="w-5 h-5 text-purple-400" />
                      <h3 className="text-xl font-bold text-textPrimary">Discovered Scientific Papers</h3>
                      <span className="text-xs px-2.5 py-0.5 rounded-full bg-primary/20 text-primary border border-primary/30 font-medium">
                        {discoveredPapers.length} Retrieved from Open Web
                      </span>
                    </div>

                    {/* Sources Queried Pills */}
                    {researchContext?.sources?.length > 0 && (
                      <div className="flex items-center gap-1.5 text-xs text-textSecondary">
                        <span>Queried:</span>
                        {researchContext.sources.map((src, i) => (
                          <span key={i} className="px-2 py-0.5 bg-surface border border-border rounded text-textPrimary font-mono text-[11px] uppercase">
                            {src}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-6">
                    {discoveredPapers.map((paper, idx) => {
                      const sourceName = paper.source?.toLowerCase() || 'arxiv';
                      let badgeStyle = 'bg-purple-500/20 text-purple-300 border-purple-500/40';
                      let badgeLabel = 'arXiv Verified';
                      
                      if (sourceName === 'pubmed') {
                        badgeStyle = 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
                        badgeLabel = 'PubMed Indexed';
                      } else if (sourceName === 'openalex') {
                        badgeStyle = 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40';
                        badgeLabel = 'OpenAlex Open Access';
                      } else if (sourceName === 'crossref') {
                        badgeStyle = 'bg-amber-500/20 text-amber-300 border-amber-500/40';
                        badgeLabel = 'Crossref Peer-Reviewed';
                      }

                      return (
                        <div key={idx} className="card bg-surface/60 border border-primary/30 relative overflow-hidden hover:border-primary/60 transition-all duration-300">
                          <div className="absolute top-0 left-0 w-1 h-full bg-gradient-to-b from-primary to-purple-500" />
                          <div className="ml-2">
                            <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-3">
                              <h4 className="text-lg font-bold text-white leading-snug">{paper.title || paper.filename}</h4>
                              <div className="flex items-center gap-2 shrink-0">
                                <span className={`text-xs px-2.5 py-1 rounded-md border font-medium ${badgeStyle}`}>
                                  {badgeLabel}
                                </span>
                                {(paper.url || paper.pdf_url) && (
                                  <a 
                                    href={paper.url || paper.pdf_url} 
                                    target="_blank" 
                                    rel="noopener noreferrer"
                                    className="flex items-center gap-1.5 text-xs px-3 py-1 rounded-md bg-surface hover:bg-background border border-border hover:border-primary text-primary transition-colors font-semibold"
                                  >
                                    Read Paper <ExternalLink className="w-3.5 h-3.5" />
                                  </a>
                                )}
                              </div>
                            </div>

                          {/* Paper Metadata: Authors & Year */}
                          <div className="flex flex-wrap items-center gap-4 text-xs text-textSecondary mb-4">
                            {paper.authors?.length > 0 && (
                              <span className="flex items-center gap-1.5 bg-background/60 px-2.5 py-1 rounded border border-border/60">
                                <Users className="w-3.5 h-3.5 text-primary" />
                                {paper.authors.join(', ')}
                              </span>
                            )}
                            {paper.year && (
                              <span className="flex items-center gap-1.5 bg-background/60 px-2.5 py-1 rounded border border-border/60">
                                <Calendar className="w-3.5 h-3.5 text-primary" />
                                {paper.year}
                              </span>
                            )}
                          </div>

                          <div className="mb-4">
                            <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                              Relevance & Summary
                            </span>
                            <p className="text-textPrimary text-sm leading-relaxed bg-background/50 p-4 rounded-lg border border-border">
                              {paper.summary}
                            </p>
                          </div>

                          {paper.important_points?.length > 0 && (
                            <div>
                              <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-2">
                                Key Contributions & Findings
                              </span>
                              <ul className="space-y-2">
                                {paper.important_points.map((point, i) => (
                                  <li key={i} className="flex items-start gap-2.5 bg-background/40 p-3 rounded-lg border border-border/60 text-sm">
                                    <CheckCircle2 className="w-4 h-4 text-primary shrink-0 mt-0.5" />
                                    <span className="text-textPrimary">{point}</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
        )}
      </div>

      {/* Tab 2: Hypothesis Generator Agent Results Section */}
      <div className={activeTab === 'hypothesis' ? 'block' : 'hidden'}>
        {!hypothesisResults ? (
          <div className="card bg-surface/50 border border-border text-center py-14 mb-12">
            {hypTask?.status === 'in-progress' ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
                <p className="text-white font-semibold">Running Hypothesis Generator Agent...</p>
                <p className="text-xs text-textSecondary">Identifying research gaps, cross-paper links, and diverse hypotheses.</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2">
                <Lightbulb className="w-8 h-8 text-textSecondary" />
                <p className="text-white font-semibold">Hypotheses Not Generated Yet</p>
                <p className="text-xs text-textSecondary">Runs automatically after Literature Search completes.</p>
              </div>
            )}
          </div>
        ) : (
        <div className="mb-12 animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
          <div className="flex items-center justify-between border-b border-border pb-4">
            <h2 className="text-2xl font-bold flex items-center gap-3">
              <Lightbulb className="w-7 h-7 text-amber-400" />
              Generated Drug Discovery Hypotheses
            </h2>
            <span className="text-xs px-3 py-1 bg-surface border border-border text-textSecondary rounded-full">
              {hypothesisResults.hypotheses?.length || 0} Hypotheses • {hypothesisResults.research_gaps?.length || 0} Gaps • {hypothesisResults.cross_paper_connections?.length || 0} Cross-Paper Links
            </span>
          </div>

          {/* Overall Reasoning Summary */}
          {hypothesisResults.overall_reasoning_summary && (
            <div className="card bg-gradient-to-br from-surface to-surface/80 border border-amber-500/40 relative overflow-hidden">
              <div className="absolute top-0 left-0 w-1.5 h-full bg-gradient-to-b from-amber-400 via-orange-500 to-primary" />
              <div className="ml-2">
                <div className="flex items-center gap-2 text-amber-400 font-bold text-sm uppercase tracking-wider mb-2">
                  <Sparkles className="w-4 h-4" />
                  Evidence-Based Reasoning Summary
                </div>
                <p className="text-textPrimary text-sm md:text-base leading-relaxed bg-background/60 p-4 rounded-lg border border-border/80">
                  {hypothesisResults.overall_reasoning_summary}
                </p>
              </div>
            </div>
          )}

          {/* Research Gaps & Cross-Paper Connections */}
          {(hypothesisResults.research_gaps?.length > 0 || hypothesisResults.cross_paper_connections?.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Research Gaps */}
              {hypothesisResults.research_gaps?.length > 0 && (
                <div className="card bg-surface/60 border border-amber-500/20 space-y-4">
                  <div className="flex items-center gap-2">
                    <Target className="w-5 h-5 text-amber-400" />
                    <h3 className="text-lg font-bold text-textPrimary">Identified Research Gaps</h3>
                  </div>
                  <div className="space-y-3">
                    {hypothesisResults.research_gaps.map((gap, i) => (
                      <div key={gap.gap_id || i} className="bg-background/50 p-4 rounded-lg border border-border/70">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
                            {gap.gap_id}
                          </span>
                          <h4 className="font-semibold text-sm text-white">{gap.title}</h4>
                        </div>
                        <p className="text-xs text-textSecondary leading-relaxed mt-1">{gap.description}</p>
                        {gap.supporting_sources?.length > 0 && (
                          <p className="text-[11px] text-textSecondary mt-2">
                            <span className="font-semibold text-textPrimary">Sources:</span> {gap.supporting_sources.join(', ')}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Cross-Paper Connections */}
              {hypothesisResults.cross_paper_connections?.length > 0 && (
                <div className="card bg-surface/60 border border-cyan-500/20 space-y-4">
                  <div className="flex items-center gap-2">
                    <GitMerge className="w-5 h-5 text-cyan-400" />
                    <h3 className="text-lg font-bold text-textPrimary">Cross-Paper Connections</h3>
                  </div>
                  <div className="space-y-3">
                    {hypothesisResults.cross_paper_connections.map((conn, i) => (
                      <div key={conn.connection_id || i} className="bg-background/50 p-4 rounded-lg border border-border/70">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                            {conn.connection_id}
                          </span>
                          <h4 className="font-semibold text-sm text-white">{conn.theme}</h4>
                        </div>
                        <p className="text-xs text-textSecondary leading-relaxed mt-1">{conn.insight}</p>
                        {conn.papers_involved?.length > 0 && (
                          <p className="text-[11px] text-textSecondary mt-2">
                            <span className="font-semibold text-textPrimary">Linked Papers:</span> {conn.papers_involved.join(' ↔ ')}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Hypotheses List */}
          {hypothesisResults.hypotheses?.length > 0 && (
            <div className="space-y-5">
              <div className="flex items-center gap-2">
                <FlaskConical className="w-5 h-5 text-primary" />
                <h3 className="text-xl font-bold text-textPrimary">Candidate Hypotheses (Diverse Perspectives)</h3>
              </div>

              <div className="grid grid-cols-1 gap-6">
                {hypothesisResults.hypotheses.map((hyp, idx) => (
                  <div
                    key={hyp.id || idx}
                    className={`card relative overflow-hidden border transition-all duration-300 ${
                      hyp.is_primary
                        ? 'bg-surface/80 border-amber-400/50 shadow-xl shadow-amber-500/5'
                        : 'bg-surface/60 border-border hover:border-primary/40'
                    }`}
                  >
                    <div
                      className={`absolute top-0 left-0 w-1.5 h-full ${
                        hyp.is_primary ? 'bg-gradient-to-b from-amber-400 to-orange-500' : 'bg-primary/70'
                      }`}
                    />
                    <div className="ml-2 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-primary/20 text-primary border border-primary/30">
                            {hyp.id}
                          </span>
                          {hyp.is_primary && (
                            <span className="text-xs font-bold px-2.5 py-1 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                              Primary Hypothesis
                            </span>
                          )}
                          <span className="text-xs px-2.5 py-1 rounded bg-background/70 text-textSecondary border border-border">
                            {hyp.perspective}
                          </span>
                          {hyp.addressed_gap && (
                            <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              Addresses {hyp.addressed_gap}
                            </span>
                          )}
                        </div>

                        {hyp.confidence_score !== null && hyp.confidence_score !== undefined && (
                          <span className="text-xs font-semibold px-2.5 py-1 rounded bg-background/70 border border-border text-textPrimary">
                            Confidence: {Math.round(hyp.confidence_score * 100)}%
                          </span>
                        )}
                      </div>

                      <div>
                        <h4 className="text-lg font-bold text-white mb-2">{hyp.title}</h4>
                        <p className="text-textPrimary text-sm leading-relaxed bg-background/60 p-4 rounded-lg border border-border">
                          {hyp.statement}
                        </p>
                      </div>

                      <div>
                        <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                          Mechanistic Rationale
                        </span>
                        <p className="text-textSecondary text-sm leading-relaxed">{hyp.mechanistic_rationale}</p>
                      </div>

                      {hyp.cross_paper_synthesis && (
                        <div>
                          <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                            Cross-Paper Synthesis
                          </span>
                          <p className="text-textSecondary text-sm leading-relaxed">{hyp.cross_paper_synthesis}</p>
                        </div>
                      )}

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {hyp.evidence_basis?.length > 0 && (
                          <div className="bg-background/40 p-4 rounded-lg border border-border/60">
                            <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider block mb-2">
                              Evidence Basis
                            </span>
                            <ul className="space-y-1.5">
                              {hyp.evidence_basis.map((ev, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                                  <span>{ev}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {hyp.testable_predictions?.length > 0 && (
                          <div className="bg-background/40 p-4 rounded-lg border border-border/60">
                            <span className="text-xs font-bold text-primary uppercase tracking-wider block mb-2">
                              Testable Predictions
                            </span>
                            <ul className="space-y-1.5">
                              {hyp.testable_predictions.map((pred, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <FlaskConical className="w-3.5 h-3.5 text-primary shrink-0 mt-0.5" />
                                  <span>{pred}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      {hyp.potential_risks?.length > 0 && (
                        <div className="bg-red-500/5 p-3.5 rounded-lg border border-red-500/20">
                          <span className="text-xs font-bold text-red-400 uppercase tracking-wider flex items-center gap-1.5 mb-1.5">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            Key Assumptions & Risks (For Critic Agent)
                          </span>
                          <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                            {hyp.potential_risks.map((risk, i) => (
                              <li key={i}>{risk}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
        )}
      </div>

      {/* Tab 3: Critic & Evidence Agent Results Section */}
      <div className={activeTab === 'critic' ? 'block' : 'hidden'}>
        {!criticResults ? (
          <div className="card bg-surface/50 border border-border text-center py-14 mb-12">
            {criticTask?.status === 'in-progress' ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
                <p className="text-white font-semibold">Running Critic &amp; Evidence Agent...</p>
                <p className="text-xs text-textSecondary">Evaluating plausibility, supporting/contradicting evidence, novelty, assumptions, and weaknesses.</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2">
                <ShieldCheck className="w-8 h-8 text-textSecondary" />
                <p className="text-white font-semibold">Critic Evaluation Not Run Yet</p>
                <p className="text-xs text-textSecondary">Runs automatically after Hypothesis Generation completes.</p>
              </div>
            )}
          </div>
        ) : (
        <div className="mb-12 animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
            <h2 className="text-2xl font-bold flex items-center gap-3">
              <ShieldCheck className="w-7 h-7 text-rose-400" />
              Critic &amp; Evidence Evaluation
            </h2>
            <div className="flex items-center gap-2">
              {criticResults.top_recommended_hypothesis_id && (
                <span className="text-xs font-bold px-3 py-1 bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 rounded-full flex items-center gap-1.5">
                  <Award className="w-3.5 h-3.5" />
                  Top Lead: {criticResults.top_recommended_hypothesis_id}
                </span>
              )}
              <span className="text-xs px-3 py-1 bg-surface border border-border text-textSecondary rounded-full">
                {criticResults.critiques?.length || 0} Evaluated
              </span>
            </div>
          </div>

          {/* Executive Critique Summary & Ranking */}
          {(criticResults.overall_critique_summary || criticResults.ranked_hypothesis_ids?.length > 0) && (
            <div className="card bg-gradient-to-br from-surface to-surface/80 border border-rose-500/40 relative overflow-hidden">
              <div className="absolute top-0 left-0 w-1.5 h-full bg-gradient-to-b from-rose-400 via-red-500 to-amber-500" />
              <div className="ml-2 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-rose-400 font-bold text-sm uppercase tracking-wider">
                    <Scale className="w-4 h-4" />
                    Scientific Rigor &amp; Evidence Verdict
                  </div>
                  {criticResults.ranked_hypothesis_ids?.length > 0 && (
                    <div className="flex items-center gap-1.5 text-xs text-textSecondary">
                      <span>Ranking:</span>
                      {criticResults.ranked_hypothesis_ids.map((id, i) => (
                        <span
                          key={id}
                          className={`px-2 py-0.5 rounded font-mono font-bold border ${
                            i === 0
                              ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                              : 'bg-background/60 text-textPrimary border-border'
                          }`}
                        >
                          #{i + 1} {id}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                {criticResults.overall_critique_summary && (
                  <p className="text-textPrimary text-sm md:text-base leading-relaxed bg-background/60 p-4 rounded-lg border border-border/80">
                    {criticResults.overall_critique_summary}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Individual Hypothesis Critiques */}
          {criticResults.critiques?.length > 0 && (
            <div className="grid grid-cols-1 gap-6">
              {criticResults.critiques.map((critique, idx) => {
                const verdictLower = (critique.verdict || '').toLowerCase();
                let verdictClass = 'bg-amber-500/20 text-amber-300 border-amber-500/40';
                let accentClass = 'bg-amber-500';
                if (verdictLower.includes('strong')) {
                  verdictClass = 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
                  accentClass = 'bg-emerald-500';
                } else if (verdictLower.includes('weak') || verdictLower.includes('refut')) {
                  verdictClass = 'bg-red-500/20 text-red-300 border-red-500/40';
                  accentClass = 'bg-red-500';
                } else if (verdictLower.includes('speculative') || verdictLower.includes('high risk')) {
                  verdictClass = 'bg-orange-500/20 text-orange-300 border-orange-500/40';
                  accentClass = 'bg-orange-500';
                }

                const isTop = critique.hypothesis_id === criticResults.top_recommended_hypothesis_id;

                return (
                  <div
                    key={critique.hypothesis_id || idx}
                    className={`card relative overflow-hidden border transition-all duration-300 ${
                      isTop
                        ? 'bg-surface/80 border-emerald-500/40 shadow-xl shadow-emerald-500/5'
                        : 'bg-surface/60 border-rose-500/25'
                    }`}
                  >
                    <div className={`absolute top-0 left-0 w-1.5 h-full ${accentClass}`} />
                    <div className="ml-2 space-y-4">
                      {/* Header */}
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                            {critique.hypothesis_id}
                          </span>
                          <span className={`text-xs font-bold px-2.5 py-1 rounded border ${verdictClass}`}>
                            {critique.verdict}
                          </span>
                          {isTop && (
                            <span className="text-xs font-bold px-2.5 py-1 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                              Recommended Lead
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="px-2.5 py-1 rounded bg-background/70 border border-border font-semibold text-white">
                            Overall: {Math.round((critique.overall_score || 0) * 100)}%
                          </span>
                        </div>
                      </div>

                      <h4 className="text-lg font-bold text-white">{critique.hypothesis_title}</h4>

                      {/* Combined Evaluation Summary */}
                      <div className="bg-background/50 p-4 rounded-lg border border-border/70">
                        <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                          Summary
                        </span>
                        <p className="text-xs text-textPrimary leading-relaxed">
                          {critique.summary ||
                            [critique.scientific_plausibility, critique.novelty_check, critique.testability]
                              .filter(Boolean)
                              .join(' ')}
                        </p>
                      </div>

                      {/* Supporting vs Contradicting Evidence */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div className="bg-emerald-500/5 p-4 rounded-lg border border-emerald-500/20">
                          <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-1.5 mb-2">
                            <ThumbsUp className="w-3.5 h-3.5" />
                            Supporting Evidence
                          </span>
                          {critique.supporting_evidence?.length > 0 ? (
                            <ul className="space-y-1.5">
                              {critique.supporting_evidence.map((item, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                                  <span>{item}</span>
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="text-xs text-textSecondary">No direct supporting evidence cited.</p>
                          )}
                        </div>

                        <div className="bg-rose-500/5 p-4 rounded-lg border border-rose-500/20">
                          <span className="text-xs font-bold text-rose-400 uppercase tracking-wider flex items-center gap-1.5 mb-2">
                            <ThumbsDown className="w-3.5 h-3.5" />
                            Contradicting Evidence &amp; Limits
                          </span>
                          {critique.contradicting_evidence?.length > 0 ? (
                            <ul className="space-y-1.5">
                              {critique.contradicting_evidence.map((item, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                                  <span>{item}</span>
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="text-xs text-textSecondary">No direct contradicting evidence identified.</p>
                          )}
                        </div>
                      </div>

                      {/* Assumption Checking & Weaknesses */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {critique.assumption_checking?.length > 0 && (
                          <div className="bg-background/40 p-4 rounded-lg border border-border/60">
                            <span className="text-xs font-bold text-amber-300 uppercase tracking-wider block mb-2">
                              Assumption Checking
                            </span>
                            <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                              {critique.assumption_checking.map((a, i) => (
                                <li key={i}>{a}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {critique.weaknesses?.length > 0 && (
                          <div className="bg-red-500/5 p-4 rounded-lg border border-red-500/20">
                            <span className="text-xs font-bold text-red-400 uppercase tracking-wider block mb-2">
                              Identified Weaknesses
                            </span>
                            <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                              {critique.weaknesses.map((w, i) => (
                                <li key={i}>{w}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      {/* Evidence Gaps & Mitigations */}
                      {(critique.evidence_gaps?.length > 0 || critique.recommended_mitigations?.length > 0) && (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          {critique.evidence_gaps?.length > 0 && (
                            <div className="bg-background/40 p-3.5 rounded-lg border border-border/60">
                              <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1.5">
                                Evidence Gaps
                              </span>
                              <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                                {critique.evidence_gaps.map((g, i) => (
                                  <li key={i}>{g}</li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {critique.recommended_mitigations?.length > 0 && (
                            <div className="bg-primary/5 p-3.5 rounded-lg border border-primary/20">
                              <span className="text-xs font-bold text-primary uppercase tracking-wider flex items-center gap-1.5 mb-1.5">
                                <Wrench className="w-3.5 h-3.5" />
                                Recommended Mitigations (For Planner)
                              </span>
                              <ul className="list-disc list-inside space-y-1 text-xs text-textPrimary">
                                {critique.recommended_mitigations.map((m, i) => (
                                  <li key={i}>{m}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
        )}
      </div>

      {/* Tab 4: Refinement & Research Planner Agent Results Section */}
      <div className={activeTab === 'planner' ? 'block' : 'hidden'}>
        {!plannerResults ? (
          <div className="card bg-surface/50 border border-border text-center py-14 mb-12">
            {plannerTask?.status === 'in-progress' ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
                <p className="text-white font-semibold">Running Refinement &amp; Research Planner Agent...</p>
                <p className="text-xs text-textSecondary">Refining hypotheses with critic feedback and compiling the detailed research plan.</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2">
                <ClipboardCheck className="w-8 h-8 text-textSecondary" />
                <p className="text-white font-semibold">Refined Hypotheses &amp; Research Plan Not Compiled Yet</p>
                <p className="text-xs text-textSecondary">Runs automatically after Critic &amp; Evidence evaluation completes.</p>
              </div>
            )}
          </div>
        ) : (
        <div className="mb-12 animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
            <h2 className="text-2xl font-bold flex items-center gap-3">
              <ClipboardCheck className="w-7 h-7 text-teal-400" />
              Refined Hypotheses &amp; Detailed Research Plan
            </h2>
            <div className="flex items-center gap-3">
              <span className="text-xs px-3 py-1 bg-surface border border-border text-textSecondary rounded-full">
                {plannerResults.refined_hypotheses?.length || 0} Refined
                {plannerResults.research_plan
                  ? ` • ${plannerResults.research_plan.methodology_phases?.length || 0} Phases`
                  : ''}
              </span>
              {plannerResults.research_plan && (
                <button
                  onClick={downloadResearchPlanMarkdown}
                  className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-teal-500/20 hover:bg-teal-500/30 text-teal-300 border border-teal-500/40 transition-colors"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export Plan (.md)
                </button>
              )}
            </div>
          </div>

          {/* Overall Refinement Summary */}
          {plannerResults.overall_summary && (
            <div className="card bg-gradient-to-br from-surface to-surface/80 border border-teal-500/40 relative overflow-hidden">
              <div className="absolute top-0 left-0 w-1.5 h-full bg-gradient-to-b from-teal-400 via-cyan-500 to-primary" />
              <div className="ml-2">
                <div className="flex items-center gap-2 text-teal-400 font-bold text-sm uppercase tracking-wider mb-2">
                  <Compass className="w-4 h-4" />
                  Refinement Strategy Summary
                </div>
                <p className="text-textPrimary text-sm md:text-base leading-relaxed bg-background/60 p-4 rounded-lg border border-border/80">
                  {plannerResults.overall_summary}
                </p>
              </div>
            </div>
          )}

          {/* Refined Hypotheses */}
          {plannerResults.refined_hypotheses?.length > 0 && (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-teal-400" />
                <h3 className="text-xl font-bold text-textPrimary">Refined Hypotheses (Post-Critic Feedback)</h3>
              </div>

              <div className="grid grid-cols-1 gap-5">
                {plannerResults.refined_hypotheses.map((rh, idx) => (
                  <div
                    key={rh.hypothesis_id || idx}
                    className={`card relative overflow-hidden border transition-all duration-300 ${
                      rh.is_primary_refined
                        ? 'bg-surface/80 border-teal-400/50 shadow-xl shadow-teal-500/5'
                        : 'bg-surface/60 border-border'
                    }`}
                  >
                    <div
                      className={`absolute top-0 left-0 w-1.5 h-full ${
                        rh.is_primary_refined ? 'bg-gradient-to-b from-teal-400 to-cyan-500' : 'bg-teal-500/50'
                      }`}
                    />
                    <div className="ml-2 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-teal-500/20 text-teal-300 border border-teal-500/30">
                            {rh.hypothesis_id}
                          </span>
                          {rh.is_primary_refined && (
                            <span className="text-xs font-bold px-2.5 py-1 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                              Primary Refined Lead
                            </span>
                          )}
                        </div>
                        {rh.updated_confidence !== null && rh.updated_confidence !== undefined && (
                          <span className="text-xs font-semibold px-2.5 py-1 rounded bg-background/70 border border-border text-textPrimary">
                            Updated Confidence: {Math.round(rh.updated_confidence * 100)}%
                          </span>
                        )}
                      </div>

                      <div>
                        <h4 className="text-lg font-bold text-white mb-1">{rh.refined_title}</h4>
                        <p className="text-textPrimary text-sm leading-relaxed bg-background/60 p-4 rounded-lg border border-border">
                          {rh.refined_statement}
                        </p>
                      </div>

                      <div>
                        <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                          Refinement Rationale
                        </span>
                        <p className="text-xs md:text-sm text-textSecondary leading-relaxed">{rh.refinement_rationale}</p>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {rh.critic_feedback_addressed?.length > 0 && (
                          <div className="bg-background/40 p-3.5 rounded-lg border border-border/60">
                            <span className="text-xs font-bold text-teal-300 uppercase tracking-wider block mb-1.5">
                              Critic Feedback Addressed
                            </span>
                            <ul className="space-y-1.5">
                              {rh.critic_feedback_addressed.map((fb, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <CheckCircle2 className="w-3.5 h-3.5 text-teal-400 shrink-0 mt-0.5" />
                                  <span>{fb}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {rh.evidence_integration?.length > 0 && (
                          <div className="bg-background/40 p-3.5 rounded-lg border border-border/60">
                            <span className="text-xs font-bold text-cyan-300 uppercase tracking-wider block mb-1.5">
                              Evidence Integrated
                            </span>
                            <ul className="space-y-1.5">
                              {rh.evidence_integration.map((ev, i) => (
                                <li key={i} className="flex items-start gap-2 text-xs text-textPrimary">
                                  <BookOpen className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                                  <span>{ev}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Detailed Research Plan (Stage 7 Output Card) */}
          {plannerResults.research_plan && (
            <div className="card bg-surface/70 border border-cyan-500/40 space-y-6 relative overflow-hidden">
              <div className="absolute top-0 left-0 w-1.5 h-full bg-gradient-to-b from-cyan-400 via-teal-500 to-emerald-500" />
              <div className="ml-2 space-y-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <span className="text-xs font-bold text-cyan-400 uppercase tracking-wider block mb-1">
                      Compiled Research Plan
                    </span>
                    <h3 className="text-2xl font-bold text-white">{plannerResults.research_plan.plan_title}</h3>
                  </div>
                  {plannerResults.research_plan.timeline_summary && (
                    <span className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5" />
                      {plannerResults.research_plan.timeline_summary}
                    </span>
                  )}
                </div>

                {/* Objective & Primary Hypothesis */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-background/50 p-4 rounded-lg border border-border">
                    <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                      Objective
                    </span>
                    <p className="text-sm text-textPrimary leading-relaxed">{plannerResults.research_plan.objective}</p>
                  </div>
                  <div className="bg-background/50 p-4 rounded-lg border border-border">
                    <span className="text-xs font-bold text-textSecondary uppercase tracking-wider block mb-1">
                      Primary Hypothesis
                    </span>
                    <p className="text-sm text-textPrimary leading-relaxed">{plannerResults.research_plan.primary_hypothesis}</p>
                  </div>
                </div>

                {/* Methodology Phases */}
                {plannerResults.research_plan.methodology_phases?.length > 0 && (
                  <div className="space-y-4">
                    <div className="flex items-center gap-2">
                      <Layers className="w-5 h-5 text-cyan-400" />
                      <h4 className="text-lg font-bold text-white">Methodology &amp; Experimental Phases</h4>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {plannerResults.research_plan.methodology_phases.map((phase, i) => (
                        <div key={phase.phase_id || i} className="bg-background/60 p-4 rounded-xl border border-border space-y-3">
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                                {phase.phase_id}
                              </span>
                              <h5 className="font-bold text-sm text-white">{phase.phase_name}</h5>
                            </div>
                            <span className="text-xs text-textSecondary font-medium">{phase.timeline}</span>
                          </div>

                          {phase.methods?.length > 0 && (
                            <div>
                              <span className="text-[11px] font-bold text-textSecondary uppercase tracking-wider block mb-1">Methods</span>
                              <ul className="list-disc list-inside space-y-1 text-xs text-textPrimary">
                                {phase.methods.map((m, idx) => <li key={idx}>{m}</li>)}
                              </ul>
                            </div>
                          )}

                          {phase.assays_or_tools?.length > 0 && (
                            <div>
                              <span className="text-[11px] font-bold text-textSecondary uppercase tracking-wider block mb-1">Tools &amp; Assays</span>
                              <div className="flex flex-wrap gap-1.5">
                                {phase.assays_or_tools.map((tool, idx) => (
                                  <span key={idx} className="text-[11px] px-2 py-0.5 rounded bg-surface border border-border text-cyan-300">
                                    {tool}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                          {phase.deliverables?.length > 0 && (
                            <div>
                              <span className="text-[11px] font-bold text-textSecondary uppercase tracking-wider block mb-1">Deliverables</span>
                              <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                                {phase.deliverables.map((d, idx) => <li key={idx}>{d}</li>)}
                              </ul>
                            </div>
                          )}

                          {phase.success_criteria && (
                            <div className="bg-emerald-500/10 px-3 py-2 rounded border border-emerald-500/30 text-xs text-emerald-300">
                              <span className="font-bold">Success Criterion: </span>{phase.success_criteria}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Resources & Expected Results */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {plannerResults.research_plan.required_resources?.length > 0 && (
                    <div className="bg-background/50 p-4 rounded-lg border border-border">
                      <span className="text-xs font-bold text-cyan-400 uppercase tracking-wider block mb-2">
                        Required Resources
                      </span>
                      <ul className="list-disc list-inside space-y-1 text-xs text-textPrimary">
                        {plannerResults.research_plan.required_resources.map((res, i) => (
                          <li key={i}>{res}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {plannerResults.research_plan.expected_results?.length > 0 && (
                    <div className="bg-background/50 p-4 rounded-lg border border-border">
                      <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider block mb-2">
                        Expected Results
                      </span>
                      <ul className="list-disc list-inside space-y-1 text-xs text-textPrimary">
                        {plannerResults.research_plan.expected_results.map((exp, i) => (
                          <li key={i}>{exp}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {/* Interpretation & Next Steps */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {plannerResults.research_plan.interpretation_guide && (
                    <div className="bg-background/50 p-4 rounded-lg border border-border">
                      <span className="text-xs font-bold text-amber-300 uppercase tracking-wider block mb-1.5">
                        Interpretation &amp; Go/No-Go Criteria
                      </span>
                      <p className="text-xs text-textPrimary leading-relaxed">
                        {plannerResults.research_plan.interpretation_guide}
                      </p>
                    </div>
                  )}

                  {plannerResults.research_plan.next_steps?.length > 0 && (
                    <div className="bg-teal-500/5 p-4 rounded-lg border border-teal-500/25">
                      <span className="text-xs font-bold text-teal-300 uppercase tracking-wider flex items-center gap-1.5 mb-2">
                        <ArrowRightCircle className="w-3.5 h-3.5" />
                        Immediate Next Steps
                      </span>
                      <ol className="list-decimal list-inside space-y-1 text-xs text-textPrimary">
                        {plannerResults.research_plan.next_steps.map((step, i) => (
                          <li key={i}>{step}</li>
                        ))}
                      </ol>
                    </div>
                  )}
                </div>

                {/* Risk Mitigations */}
                {plannerResults.research_plan.risk_mitigations?.length > 0 && (
                  <div className="bg-background/40 p-4 rounded-lg border border-border/70">
                    <span className="text-xs font-bold text-rose-300 uppercase tracking-wider block mb-1.5">
                      Contingency &amp; Risk Mitigations
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-xs text-textSecondary">
                      {plannerResults.research_plan.risk_mitigations.map((rm, i) => (
                        <li key={i}>{rm}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
        )}
      </div>
    </div>
  );
}
