"""Explicit in-process registry. No Maa AgentServer, IPC, or background server."""
class Registry:
    actions={}
    recognitions={}

    @classmethod
    def custom_action(cls,name):
        def register(kind): cls.actions[name]=kind; return kind
        return register

    @classmethod
    def custom_recognition(cls,name):
        def register(kind): cls.recognitions[name]=kind; return kind
        return register
