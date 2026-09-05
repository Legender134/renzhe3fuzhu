# Curated from MR3A commit e0c17b978aa350da823721f7cbdc8b0b65620d46 (MIT); see vendor/mr3a/LICENSE.
from __future__ import annotations
import json, sys, random
from typing import Optional, Union
from logging import getLogger
from maa.custom_action import CustomAction
from maa.custom_recognition import CustomRecognition
from mr3a_registry import Registry as AgentServer
logger = getLogger("mr3a")

@AgentServer.custom_recognition("Count")
class Count(CustomRecognition):
    """
    节点匹配次数计数器，task_id变化时自动重置

    参数格式:
    {
        "target": int,
        "recognition": dict
    }

    字段说明:
    - target: 目标匹配次数，默认sys.maxsize
    - recognition: v2协议的recognition字段
      - type: 识别类型，默认DirectHit
      - param: 识别相关字段
    """

    record = {}

    def __init__(self):
        super().__init__()
        # 生成形如 count_16位数字 的唯一标志符
        self._identifier = f"count_{random.randint(1000000000000000, 9999999999999999)}"
        # 上次使用时的 task_id
        self._pre_task_id = 0
        logger.debug(f"Count实例创建，标志符: {self._identifier}")

    @classmethod
    def reset_count(cls, node_name: Optional[str] = None) -> None:
        """
        重置计数器

        Args:
            node_name: 要重置的节点名称；若该节点尚未执行过 Count，视为已为 0。
                       为 None 时重置所有节点。
        """
        if node_name is None:
            cls.record.clear()
            logger.debug("重置所有Count计数器")
        elif node_name in cls.record:
            del cls.record[node_name]
            logger.debug(f"重置Count计数器: {node_name}")
        else:
            logger.debug(f"Count计数器未初始化，视为已为 0: {node_name}")

    def analyze(
        self,
        context: Context,
        argv: CustomRecognition.AnalyzeArg,
    ) -> Union[CustomRecognition.AnalyzeResult, Optional[RectType]]:
        try:
            params = json.loads(argv.custom_recognition_param)
            if not params:
                params = {"target": sys.maxsize, "recognition": {"type": "DirectHit"}}
            target_count = params.get("target", sys.maxsize)
            recognition = params.get("recognition", {"type": "DirectHit"})

            if not isinstance(target_count, int) or target_count < 0:
                logger.error(f"无效的target值: {target_count}")
                return None

            node_name = argv.node_name

            # task_id 发生变化，重置计数器
            if argv.task_detail.task_id != self._pre_task_id:
                Count.reset_count()
                self._pre_task_id = argv.task_detail.task_id

            # 初始化节点数据
            if node_name not in Count.record:
                Count.record[node_name] = {"count": 0, "target": target_count}

            # 未达指定次数
            if Count.record[node_name]["count"] < target_count:
                context.override_pipeline(
                    {self._identifier: {"recognition": recognition}}
                )
                reco_detail = context.run_recognition(self._identifier, argv.image)

                # 识别成功
                if reco_detail and reco_detail.hit:
                    Count.record[node_name]["count"] += 1
                    # logger.debug(
                    #     f"Count识别成功: {node_name}, 当前计数: {Count.record[node_name]['count']}"
                    # )
                    return CustomRecognition.AnalyzeResult(
                        box=reco_detail.box,
                        detail={
                            "node": node_name,
                            "count": Count.record[node_name]["count"],
                        },
                    )
                else:
                    # 识别失败
                    return None
            else:
                # 已达指定次数
                return None

        except Exception as e:
            logger.error(f"Count识别失败: {e}")
            return None

@AgentServer.custom_action("ResetCount")
class ResetCount(CustomAction):
    """
    重置计数器（幂等：目标节点未初始化时视为已为 0）。

    参数格式:
    {
        "node_name": String # 目标计数器节点名称；省略或空则重置全部节点
    }
    """

    def run(
        self,
        context: Context,
        argv: CustomAction.RunArg,
    ) -> CustomAction.RunResult:

        if not argv.custom_action_param:
            Count.reset_count()
            return CustomAction.RunResult(success=True)

        param = json.loads(argv.custom_action_param)
        if not param:
            Count.reset_count()
            return CustomAction.RunResult(success=True)

        node_name = param.get("node_name", None)
        Count.reset_count(node_name)
        return CustomAction.RunResult(success=True)
