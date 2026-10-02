import { Panel, DemoTag } from "../ui";
import { AiChat } from "./AiAssistant";
import { analyticsService } from "@/services";
import { useDemo } from "../DemoContext";

export default function AiModule() {
  const d = useDemo();
  return (
    <div className="space-y-6" data-testid="ai-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Cinex AI</h1><p className="text-sm muted mt-1">Ask your business anything. Get actions, not just answers.</p></div>
        <DemoTag>Simulated answers</DemoTag>
      </div>
      <div className="grid lg:grid-cols-[1.5fr_1fr] gap-4">
        <Panel><AiChat /></Panel>
        <Panel title="What should I do today?" sub="Daily Action Center">
          <ol className="space-y-3">{analyticsService.actions().map((a, i) => <li key={a.id} className="card-2 p-3 text-sm"><p className="font-semibold"><span className="text-[var(--gold)] num mr-2">{i + 1}</span>{a.title}</p><p className="text-xs text-[var(--text-3)] mt-1">{a.body}</p><button className="text-xs text-[var(--gold)] mt-2" onClick={() => d.go(a.target)} data-testid={`ai-module-action-${a.id}`}>{a.cta} →</button></li>)}</ol>
        </Panel>
      </div>
    </div>
  );
}
