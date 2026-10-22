from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

class ToolCallRecord(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0

class AgentStep(BaseModel):
    step_index: int
    thought: Optional[str] = None
    tool_calls: List[ToolCallRecord] = Field(default_factory=list)
    assistant_message: Optional[str] = None
    timestamp: str

class AgentTrajectory(BaseModel):
    task_id: str
    agent_version: str
    model_name: str
    user_input: str
    steps: List[AgentStep] = Field(default_factory=list)
    final_answer: str = ""
    tool_calls_sequence: List[str] = Field(default_factory=list)
    database_mutations: List[Dict[str, Any]] = Field(default_factory=list)
    initial_db_state: Dict[str, Any] = Field(default_factory=dict)
    final_db_state: Dict[str, Any] = Field(default_factory=dict)
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost: float = 0.0
    is_error: bool = False
    error_message: Optional[str] = None
