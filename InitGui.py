# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# InitGui.py


def _bootstrap_clickfactory(_init_globals):
    import os
    import sys
    import types
    import inspect
    import importlib
    import importlib.abc
    import importlib.machinery
    import importlib.util
    import FreeCAD
    import FreeCADGui

    def _norm_path(p):
        return os.path.normcase(os.path.normpath(os.path.abspath(p)))

    def _is_valid_wb_root(p):
        if not p or not isinstance(p, str):
            return False
        if p.startswith("<") and p.endswith(">"):
            return False
        return (
            os.path.isdir(p)
            and os.path.isfile(os.path.join(p, "Core", "Controller.py"))
            and os.path.isfile(os.path.join(p, "Core", "Language.py"))
            and os.path.isfile(os.path.join(p, "Core", "QtCompat.py"))
        )

    def _resolve_base_path():
        candidates = []

        for key in ("__file__", "InstallFile", "File"):
            val = _init_globals.get(key)
            if val and isinstance(val, str):
                candidates.append(os.path.dirname(os.path.abspath(val)))
        for key in ("Dir", "ModDir"):
            val = _init_globals.get(key)
            if val and isinstance(val, str):
                candidates.append(os.path.abspath(val))

        frame = inspect.currentframe()
        depth = 0
        while frame is not None and depth < 15:
            co_fn = frame.f_code.co_filename
            if co_fn and not (co_fn.startswith("<") and co_fn.endswith(">")):
                candidates.append(os.path.dirname(os.path.abspath(co_fn)))
            for key in ("InstallFile", "File"):
                val = frame.f_locals.get(key)
                if val and isinstance(val, str):
                    candidates.append(os.path.dirname(os.path.abspath(val)))
            for key in ("Dir", "ModDir"):
                val = frame.f_locals.get(key)
                if val and isinstance(val, str):
                    candidates.append(os.path.abspath(val))
            frame = frame.f_back
            depth += 1

        for cand in candidates:
            if _is_valid_wb_root(cand):
                return cand

        mod_roots = []
        for getter_name in ("getUserAppDataDir", "getHomePath"):
            getter = getattr(FreeCAD, getter_name, None)
            if callable(getter):
                try:
                    mod_roots.append(os.path.join(getter(), "Mod"))
                except Exception:
                    pass
        try:
            u_data = FreeCAD.ConfigGet("UserAppData")
            if u_data:
                mod_roots.append(os.path.join(u_data, "Mod"))
        except Exception:
            pass

        matched = []
        for m_root in mod_roots:
            if os.path.isdir(m_root):
                try:
                    for entry in os.listdir(m_root):
                        sub = os.path.join(m_root, entry)
                        if _is_valid_wb_root(sub):
                            pkg_xml = os.path.join(sub, "package.xml")
                            is_exact = False
                            if os.path.isfile(pkg_xml):
                                try:
                                    with open(pkg_xml, "r", encoding="utf-8", errors="ignore") as f:
                                        txt = f.read()
                                    if "ClickFactory" in txt or "RingWorkbench" in txt:
                                        is_exact = True
                                except Exception:
                                    pass
                            if is_exact:
                                return sub
                            matched.append(sub)
                except Exception:
                    pass

        if matched:
            return matched[0]

        raise RuntimeError("ClickFactory Workbench base directory could not be resolved.")

    base_path = _resolve_base_path()
    norm_base = _norm_path(base_path)
    real_base = _norm_path(os.path.realpath(base_path))
    this_init_norm = _norm_path(os.path.join(base_path, "InitGui.py"))

    def _is_under_base(file_path):
        if not file_path or not isinstance(file_path, str):
            return False
        if file_path.startswith("<") and file_path.endswith(">"):
            return False
        for target in (_norm_path(file_path), _norm_path(os.path.realpath(file_path))):
            for root in (norm_base, real_base):
                try:
                    if os.path.commonpath([target, root]) == root:
                        return True
                except ValueError:
                    continue
        return False

    if all(_norm_path(p) != norm_base for p in sys.path if isinstance(p, str) and p):
        sys.path.append(base_path)

    icons_dir = os.path.join(base_path, "icons").replace("\\", "/")
    if os.path.exists(icons_dir):
        FreeCADGui.addIconPath(icons_dir)

    state = {
        "context_depth": 0,
        "packages": {},
        "ns_paths": {},
        "module_cache": {},
    }

    class _ImportContext:
        def __enter__(self):
            state["context_depth"] += 1
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            state["context_depth"] = max(0, state["context_depth"] - 1)

    def _get_caller_file():
        depth = 2
        while depth < 30:
            try:
                frame = sys._getframe(depth)
            except ValueError:
                break
            co_fn = frame.f_code.co_filename or ""
            if not co_fn or (co_fn.startswith("<") and co_fn.endswith(">")):
                co_fn = frame.f_globals.get("__file__", "") or ""

            if co_fn and not (co_fn.startswith("<") and co_fn.endswith(">")):
                norm_fn = _norm_path(co_fn)
                if norm_fn != this_init_norm and "importlib" not in norm_fn:
                    return co_fn
            depth += 1
        return ""

    def _foreign_target_exists(top_name, rel_parts):
        for entry in list(sys.path):
            if not entry or not isinstance(entry, str):
                continue
            if _is_under_base(entry):
                continue
            pkg_cand = os.path.join(entry, top_name)
            if not os.path.isdir(pkg_cand):
                continue
            if not rel_parts:
                return True
            target = os.path.join(pkg_cand, *rel_parts)
            if os.path.isfile(target + ".py") or os.path.isdir(target):
                return True
        return False

    def _is_foreign_caller(top_name=None, rel_parts=None):
        if state["context_depth"] > 0:
            return False
        caller_file = _get_caller_file()
        if not caller_file or _is_under_base(caller_file):
            return False
        if top_name is not None:
            return _foreign_target_exists(top_name, rel_parts)
        return True

    class _ClickFactoryNamespacePath(list):
        def __init__(self, primary_dir, pkg_name, extra_dirs=None):
            super().__init__([primary_dir])
            self._primary_dir = primary_dir
            self._pkg_name = pkg_name
            self._extra_dirs = []
            if extra_dirs:
                for d in extra_dirs:
                    self.add_external_dir(d)

        def add_external_dir(self, d):
            if not d or not isinstance(d, str) or not os.path.isdir(d):
                return
            if _is_under_base(d):
                return
            nd = _norm_path(d)
            if all(_norm_path(x) != nd for x in self._extra_dirs):
                self._extra_dirs.append(d)

        def __iter__(self):
            seen = {_norm_path(self._primary_dir), real_base}
            foreign_dirs = []

            for d in list(self._extra_dirs):
                if os.path.isdir(d):
                    nd = _norm_path(d)
                    if nd not in seen:
                        seen.add(nd)
                        foreign_dirs.append(d)

            for entry in list(sys.path):
                if not entry or not isinstance(entry, str) or _is_under_base(entry):
                    continue
                cand = os.path.join(entry, self._pkg_name)
                if os.path.isdir(cand):
                    nc = _norm_path(cand)
                    if nc not in seen:
                        seen.add(nc)
                        foreign_dirs.append(cand)

            if foreign_dirs and _is_foreign_caller(self._pkg_name, None):
                return iter(foreign_dirs + [self._primary_dir])
            return iter([self._primary_dir] + foreign_dirs)

    def _get_ns_path(pkg_name):
        pkg_dir = os.path.join(base_path, pkg_name)
        ns_path = state["ns_paths"].get(pkg_name)
        if ns_path is None:
            ns_path = _ClickFactoryNamespacePath(pkg_dir, pkg_name)
            state["ns_paths"][pkg_name] = ns_path
        return ns_path

    class _ClickFactoryFinder(importlib.abc.MetaPathFinder):
        _clickfactory_base = norm_base

        def find_spec(self, fullname, path=None, target=None):
            top_name, sep, rest = fullname.partition(".")
            if top_name not in ("Core", "Tool"):
                return None

            pkg_dir = os.path.join(base_path, top_name)
            if not os.path.isdir(pkg_dir):
                return None

            if not sep:
                if _is_foreign_caller(top_name, None):
                    return None
                ns_path = _get_ns_path(top_name)
                init_py = os.path.join(pkg_dir, "__init__.py")
                if os.path.isfile(init_py):
                    return importlib.util.spec_from_file_location(
                        top_name, init_py, submodule_search_locations=ns_path
                    )
                spec = importlib.machinery.ModuleSpec(top_name, loader=None, is_package=True)
                spec.submodule_search_locations = ns_path
                return spec

            rel_parts = rest.split(".")
            if any(not p for p in rel_parts):
                return None

            if _is_foreign_caller(top_name, rel_parts):
                return None

            target_base = os.path.join(pkg_dir, *rel_parts)
            init_py = os.path.join(target_base, "__init__.py")
            if os.path.isfile(init_py):
                return importlib.util.spec_from_file_location(
                    fullname, init_py, submodule_search_locations=[target_base]
                )

            py_file = target_base + ".py"
            if os.path.isfile(py_file):
                return importlib.util.spec_from_file_location(fullname, py_file)

            if os.path.isdir(target_base):
                spec = importlib.machinery.ModuleSpec(fullname, loader=None, is_package=True)
                spec.submodule_search_locations = [target_base]
                return spec

            return None

    sys.meta_path[:] = [
        f for f in sys.meta_path
        if getattr(f, "_clickfactory_base", None) != norm_base
    ]
    sys.meta_path.insert(0, _ClickFactoryFinder())

    def _list_local_submodules(pkg_name):
        pkg_dir = os.path.join(base_path, pkg_name)
        names = set()
        if os.path.isdir(pkg_dir):
            try:
                for fn in os.listdir(pkg_dir):
                    if fn.endswith(".py") and fn != "__init__.py":
                        names.add(fn[:-3])
                    elif os.path.isdir(os.path.join(pkg_dir, fn)) and not fn.startswith((".", "__")):
                        names.add(fn)
            except Exception:
                pass
        return names

    def _ensure_cf_modules_bound():
        reserved_attrs = {
            "__name__", "__doc__", "__package__", "__loader__",
            "__spec__", "__path__", "__file__", "__cached__", "__builtins__"
        }

        for pkg_name in ("Core", "Tool"):
            pkg_dir = os.path.join(base_path, pkg_name)
            if not os.path.isdir(pkg_dir):
                continue

            ns_path = _get_ns_path(pkg_name)
            local_names = _list_local_submodules(pkg_name)

            cf_pkg = state["packages"].get(pkg_name)
            if cf_pkg is None:
                init_py = os.path.join(pkg_dir, "__init__.py")
                if os.path.isfile(init_py):
                    spec = importlib.util.spec_from_file_location(
                        pkg_name, init_py, submodule_search_locations=ns_path
                    )
                    cf_pkg = importlib.util.module_from_spec(spec)
                    state["packages"][pkg_name] = cf_pkg
                    sys.modules[pkg_name] = cf_pkg
                    spec.loader.exec_module(cf_pkg)
                else:
                    cf_pkg = types.ModuleType(pkg_name)
                    cf_pkg.__package__ = pkg_name
                    cf_pkg.__path__ = ns_path
                    spec = importlib.machinery.ModuleSpec(pkg_name, loader=None, is_package=True)
                    spec.submodule_search_locations = ns_path
                    cf_pkg.__spec__ = spec
                    state["packages"][pkg_name] = cf_pkg

            existing_pkg = sys.modules.get(pkg_name)
            if existing_pkg is not None and existing_pkg is not cf_pkg:
                for ext_p in getattr(existing_pkg, "__path__", []):
                    ns_path.add_external_dir(ext_p)
                ext_file = getattr(existing_pkg, "__file__", None)
                if ext_file:
                    ns_path.add_external_dir(os.path.dirname(ext_file))
                for attr_k, attr_v in list(existing_pkg.__dict__.items()):
                    if attr_k not in reserved_attrs and attr_k not in local_names and not hasattr(cf_pkg, attr_k):
                        setattr(cf_pkg, attr_k, attr_v)

            cf_pkg.__path__ = ns_path
            sys.modules[pkg_name] = cf_pkg

            for sub_name in local_names:
                full_name = f"{pkg_name}.{sub_name}"
                curr_mod = sys.modules.get(full_name)
                if curr_mod is not None:
                    if _is_under_base(getattr(curr_mod, "__file__", None)):
                        state["module_cache"][full_name] = curr_mod
                        setattr(cf_pkg, sub_name, curr_mod)
                    else:
                        cached_mod = state["module_cache"].get(full_name)
                        if cached_mod is not None:
                            sys.modules[full_name] = cached_mod
                            setattr(cf_pkg, sub_name, cached_mod)
                        else:
                            sys.modules.pop(full_name, None)
                else:
                    cached_mod = state["module_cache"].get(full_name)
                    if cached_mod is not None:
                        sys.modules[full_name] = cached_mod
                        setattr(cf_pkg, sub_name, cached_mod)

    try:
        with _ImportContext():
            _ensure_cf_modules_bound()

            import Core.QtCompat  # noqa: F401
            import Core.Language as Language
            import Core.Dictionary as Dictionary
            import Core.Progress  # noqa: F401
            import Core.Controller as Controller

            _ensure_cf_modules_bound()

            Language.init_language()
            Dictionary.load_dictionary()

            Controller.register_workbench(base_path)

            wbs = FreeCADGui.listWorkbenches()
            for wb_name in ("RingWorkbench", "ConstructionWorkbench"):
                wb_inst = wbs.get(wb_name)
                if wb_inst is None:
                    continue
                wb_cls = wb_inst.__class__
                _init_globals[wb_name] = wb_cls

                if not getattr(wb_cls, "_cf_import_protected", False):
                    orig_init = wb_cls.Initialize

                    def _make_wrapped_init(_orig):
                        def _wrapped_init(self, *args, **kwargs):
                            with _ImportContext():
                                _ensure_cf_modules_bound()
                                try:
                                    return _orig(self, *args, **kwargs)
                                finally:
                                    _ensure_cf_modules_bound()
                        return _wrapped_init

                    orig_act = getattr(wb_cls, "Activated", None)

                    def _make_wrapped_activated(_orig_a):
                        def _wrapped_activated(self, *args, **kwargs):
                            _ensure_cf_modules_bound()
                            if callable(_orig_a):
                                return _orig_a(self, *args, **kwargs)
                        return _wrapped_activated

                    wb_cls.Initialize = _make_wrapped_init(orig_init)
                    wb_cls.Activated = _make_wrapped_activated(orig_act)
                    wb_cls._cf_import_protected = True

    except Exception as e:
        import traceback
        from FreeCAD import Console
        Console.PrintError(f"[ClickFactory] Core could not be loaded: {str(e)}\n")
        Console.PrintError(traceback.format_exc())

    # 3つ目のワークベンチ「KOTOHORI」。ここで失敗しても、ほかの2つには影響しない
    try:
        import Kotohori.workbench as kotohori_workbench
        kotohori_cls = kotohori_workbench.register()
        if kotohori_cls is not None:
            _init_globals["KotohoriWorkbench"] = kotohori_cls
    except Exception as e:
        import traceback
        from FreeCAD import Console
        Console.PrintError(f"[ClickFactory] KOTOHORI could not be loaded: {str(e)}\n")
        Console.PrintError(traceback.format_exc())


_bootstrap_clickfactory(globals())
del _bootstrap_clickfactory