from .errors import StepError
from app.language import tr
from .names import CodeNames
from .operations import free_operations, registry
from .steps import FIRST, LOOPS
from .script import EMPTY, NOTE, PAGE_OPEN, STATES, ScriptError, bind, finish

Durum = type("Durum", (), STATES)


def names(runtime):
    if runtime.names is None:
        runtime.names = CodeNames(runtime.project)
    return runtime.names


def execute(label, spec, target):
    from .runtime import current
    runtime = current()
    if not spec["enabled"] or spec["action"] == "comment":
        return () if spec["action"] in LOOPS else None

    if spec["action"] == FIRST:
        raise StepError(tr("Python testinde “{}” yerine if / elif yaz.", label))

    def run():
        if spec.get("condition"):
            met, result, _ = runtime.meets(spec["action"], target, spec["params"], spec.get("timeout"))
            if met and "store" in spec:
                runtime.variables[spec["store"]] = result
            return met
        result = runtime.action(spec["action"], target, spec["params"], spec.get("timeout"))
        if "store" in spec:
            runtime.variables[spec["store"]] = result
        return runtime.looping(spec["action"], spec["params"], result) if spec["action"] in LOOPS else result

    if runtime.python_step is None:
        return run()
    with runtime.python_step(label):
        return run()


def build(operation, args, kwargs):
    try:
        return finish(*bind(operation, args, kwargs))
    except ScriptError as exc:
        raise StepError(str(exc)) from exc


class Nesne:
    __slots__ = ("path",)

    def __init__(self, path):
        object.__setattr__(self, "path", path)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Nesne(f"{self.path}.{name}")

    def __repr__(self):
        return self.path

    def __call__(self, *args, **kwargs):
        from .runtime import current
        owner, _, name = self.path.rpartition(".")
        known = names(current())
        if name == PAGE_OPEN.name and owner not in known.objects:
            return execute(f"{PAGE_OPEN.label}: {owner}", build(PAGE_OPEN, args, kwargs), "")
        operation, found = registry().get(name), known.find(owner)
        if found is None:
            raise StepError(tr("“{}” projede kayıtlı bir nesne değil.", owner))
        if operation is None or operation.target_kind != "object":
            raise StepError(tr("“{}” işlemi bu nesnede yok.", name))
        return execute(f"{operation.label}: {found.label}", build(operation, args, kwargs), found.target)


def nesne(path):
    return Nesne(path)


def free_call(operation):
    def call(*args, **kwargs):
        target = kwargs.pop("hedef", "")
        return execute(operation.label, build(operation, args, kwargs), target)
    call.__name__ = operation.name
    return call


def empty_step(**_):
    raise StepError(tr("Bu adım boş. İşlemini seç veya adımı sil."))


def script_globals(runtime):
    result = {operation.name: free_call(operation) for operation in (*free_operations(), NOTE)}
    result.update({"Durum": Durum, "nesne": nesne, EMPTY: empty_step})
    known = names(runtime)
    result.update((path.split(".")[0], Nesne(path.split(".")[0])) for path in known.former)
    result.update((root, Nesne(root)) for root in known.children())
    return result
