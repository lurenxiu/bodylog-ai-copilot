import { Button } from "@/components/ui/button";
import { InboxItemInput } from "./inbox-item-input";
import useInterruptedActions from "../hooks/use-interrupted-actions";
import { HumanInterrupt } from "@langchain/langgraph/prebuilt";
import { ChevronUp } from "lucide-react";

interface ThreadActionsViewProps {
  interrupt: HumanInterrupt;
  onCollapse: () => void;
}

export function ThreadActionsView({
  interrupt,
  onCollapse,
}: ThreadActionsViewProps) {
  const {
    acceptAllowed,
    hasEdited,
    hasAddedResponse,
    streaming,
    supportsMultipleMethods,
    streamFinished,
    loading,
    handleSubmit,
    handleIgnore,
    setSelectedSubmitType,
    setHasAddedResponse,
    setHasEdited,
    humanResponse,
    setHumanResponse,
    initialHumanInterruptEditValue,
  } = useInterruptedActions({
    interrupt,
  });
  const actionsDisabled = loading || streaming;
  const ignoreAllowed = interrupt.config.allow_ignore;

  return (
    <div className="flex w-full flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between w-full gap-3">
        <div>
          <p className="text-lg font-semibold text-gray-900">身体状态记录</p>
          <p className="mt-1 text-sm text-gray-600">
            请核对提取结果。未经你的确认，这条记录不会保存。
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="gap-1 text-gray-600"
          onClick={onCollapse}
        >
          <ChevronUp className="size-4" />
          收起
        </Button>
      </div>

      <InboxItemInput
        acceptAllowed={acceptAllowed}
        hasEdited={hasEdited}
        hasAddedResponse={hasAddedResponse}
        interruptValue={interrupt}
        humanResponse={humanResponse}
        initialValues={initialHumanInterruptEditValue.current}
        setHumanResponse={setHumanResponse}
        streaming={streaming}
        streamFinished={streamFinished}
        supportsMultipleMethods={supportsMultipleMethods}
        setSelectedSubmitType={setSelectedSubmitType}
        setHasAddedResponse={setHasAddedResponse}
        setHasEdited={setHasEdited}
        handleSubmit={handleSubmit}
      />

      {ignoreAllowed && (
        <Button
          variant="ghost"
          className="self-start text-gray-600 hover:text-red-600"
          onClick={handleIgnore}
          disabled={actionsDisabled}
        >
          取消这条记录
        </Button>
      )}
    </div>
  );
}
