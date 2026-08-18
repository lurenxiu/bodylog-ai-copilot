import { ThreadActionsView } from "./components/thread-actions-view";
import { useState } from "react";
import { HumanInterrupt } from "@langchain/langgraph/prebuilt";
import { ChevronDown, ChevronUp, ClipboardCheck } from "lucide-react";

interface ThreadViewProps {
  interrupt: HumanInterrupt | HumanInterrupt[];
}

export function ThreadView({ interrupt }: ThreadViewProps) {
  const interruptObj = Array.isArray(interrupt) ? interrupt[0] : interrupt;
  const [isExpanded, setIsExpanded] = useState(false);

  return (
    <div className="w-full overflow-hidden rounded-2xl border border-emerald-100 bg-emerald-50/40 shadow-sm">
      <button
        type="button"
        className="flex w-full items-center justify-between gap-4 p-4 text-left transition-colors hover:bg-emerald-50"
        onClick={() => setIsExpanded((value) => !value)}
        aria-expanded={isExpanded}
      >
        <span className="flex items-center gap-3">
          <span className="rounded-xl bg-emerald-100 p-2 text-emerald-700">
            <ClipboardCheck className="size-5" />
          </span>
          <span>
            <span className="block font-medium text-gray-900">
              查看记录草稿
            </span>
            <span className="mt-0.5 block text-sm text-gray-600">
              确认后才会保存，你可以先检查或修改
            </span>
          </span>
        </span>
        {isExpanded ? (
          <ChevronUp className="size-5 shrink-0 text-gray-500" />
        ) : (
          <ChevronDown className="size-5 shrink-0 text-gray-500" />
        )}
      </button>

      {isExpanded && (
        <div className="border-t border-emerald-100 bg-white p-4 sm:p-6">
          <ThreadActionsView
            interrupt={interruptObj}
            onCollapse={() => setIsExpanded(false)}
          />
        </div>
      )}
    </div>
  );
}
