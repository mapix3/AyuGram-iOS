import Foundation
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

typealias AyuGramPythonObject = UnsafeMutableRawPointer

final class AyuGramPythonLibrary {
    typealias Function = @convention(c) (AyuGramPythonObject?, AyuGramPythonObject?) -> AyuGramPythonObject?
    typealias AuditHook = @convention(c) (UnsafePointer<CChar>?, AyuGramPythonObject?, UnsafeMutableRawPointer?) -> Int32

    struct Failure: Error {
        let text: String
    }

    private typealias Wide = UnsafeMutablePointer<Int32>

    private let handle: UnsafeMutableRawPointer
    private let setProgramName: @convention(c) (Wide?) -> Void
    private let setPath: @convention(c) (Wide?) -> Void
    private let initialize: @convention(c) (Int32) -> Void
    private let setSystemObject: @convention(c) (UnsafePointer<CChar>?, AyuGramPythonObject?) -> Int32
    private let addAuditHook: @convention(c) (AuditHook?, UnsafeMutableRawPointer?) -> Int32
    private let saveThreadFunction: @convention(c) () -> UnsafeMutableRawPointer?
    private let restoreThreadFunction: @convention(c) (UnsafeMutableRawPointer?) -> Void
    private let ensureFunction: @convention(c) () -> Int32
    private let releaseFunction: @convention(c) (Int32) -> Void
    private let newFunction: @convention(c) (UnsafeMutableRawPointer?, AyuGramPythonObject?, AyuGramPythonObject?) -> AyuGramPythonObject?
    private let addModule: @convention(c) (UnsafePointer<CChar>?) -> AyuGramPythonObject?
    private let importModuleFunction: @convention(c) (UnsafePointer<CChar>?) -> AyuGramPythonObject?
    private let moduleDictionary: @convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?
    private let setDictionaryItem: @convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?, AyuGramPythonObject?) -> Int32
    private let newString: @convention(c) (UnsafePointer<CChar>?, Int) -> AyuGramPythonObject?
    private let stringBytes: @convention(c) (AyuGramPythonObject?, UnsafeMutablePointer<Int>?) -> UnsafePointer<CChar>?
    private let bytesContent: @convention(c) (AyuGramPythonObject?, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?, UnsafeMutablePointer<Int>?) -> Int32
    private let filePath: @convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?
    private let newTuple: @convention(c) (Int) -> AyuGramPythonObject?
    private let setTupleItem: @convention(c) (AyuGramPythonObject?, Int, AyuGramPythonObject?) -> Int32
    private let tupleItem: @convention(c) (AyuGramPythonObject?, Int) -> AyuGramPythonObject?
    private let tupleSize: @convention(c) (AyuGramPythonObject?) -> Int
    private let callObject: @convention(c) (AyuGramPythonObject?, AyuGramPythonObject?) -> AyuGramPythonObject?
    private let attribute: @convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?) -> AyuGramPythonObject?
    private let describe: @convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?
    private let objectType: @convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?
    private let typeFlags: @convention(c) (AyuGramPythonObject?) -> UInt
    private let longValue: @convention(c) (AyuGramPythonObject?) -> Int64
    private let unsignedValue: @convention(c) (AyuGramPythonObject?) -> UInt
    private let decrease: @convention(c) (AyuGramPythonObject?) -> Void
    private let errorOccurred: @convention(c) () -> AyuGramPythonObject?
    private let errorClear: @convention(c) () -> Void
    private let errorSet: @convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?) -> Void
    private let errorFetch: @convention(c) (UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?) -> Void
    private let errorNormalize: @convention(c) (UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?) -> Void
    private let interruptThread: @convention(c) (UInt, AyuGramPythonObject?) -> Int32
    private let systemExit: AyuGramPythonObject
    private let permissionError: AyuGramPythonObject

    init(path: String) throws {
        guard let handle = dlopen(path, RTLD_NOW | RTLD_GLOBAL) else {
            throw Failure(text: dlerror().map { String(cString: $0) } ?? "the library cannot be opened")
        }
        func load<T>(_ name: String, _ type: T.Type) throws -> T {
            guard let address = dlsym(handle, name) else {
                throw Failure(text: name + " is missing from the library")
            }
            return unsafeBitCast(address, to: type)
        }
        func object(_ name: String) throws -> AyuGramPythonObject {
            guard let address = dlsym(handle, name), let value = address.load(as: AyuGramPythonObject?.self) else {
                throw Failure(text: name + " is missing from the library")
            }
            return value
        }
        self.handle = handle
        self.setProgramName = try load("Py_SetProgramName", (@convention(c) (Wide?) -> Void).self)
        self.setPath = try load("Py_SetPath", (@convention(c) (Wide?) -> Void).self)
        self.initialize = try load("Py_InitializeEx", (@convention(c) (Int32) -> Void).self)
        self.setSystemObject = try load("PySys_SetObject", (@convention(c) (UnsafePointer<CChar>?, AyuGramPythonObject?) -> Int32).self)
        self.addAuditHook = try load("PySys_AddAuditHook", (@convention(c) (AuditHook?, UnsafeMutableRawPointer?) -> Int32).self)
        self.saveThreadFunction = try load("PyEval_SaveThread", (@convention(c) () -> UnsafeMutableRawPointer?).self)
        self.restoreThreadFunction = try load("PyEval_RestoreThread", (@convention(c) (UnsafeMutableRawPointer?) -> Void).self)
        self.ensureFunction = try load("PyGILState_Ensure", (@convention(c) () -> Int32).self)
        self.releaseFunction = try load("PyGILState_Release", (@convention(c) (Int32) -> Void).self)
        self.newFunction = try load("PyCFunction_NewEx", (@convention(c) (UnsafeMutableRawPointer?, AyuGramPythonObject?, AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.addModule = try load("PyImport_AddModule", (@convention(c) (UnsafePointer<CChar>?) -> AyuGramPythonObject?).self)
        self.importModuleFunction = try load("PyImport_ImportModule", (@convention(c) (UnsafePointer<CChar>?) -> AyuGramPythonObject?).self)
        self.moduleDictionary = try load("PyModule_GetDict", (@convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.setDictionaryItem = try load("PyDict_SetItemString", (@convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?, AyuGramPythonObject?) -> Int32).self)
        self.newString = try load("PyUnicode_FromStringAndSize", (@convention(c) (UnsafePointer<CChar>?, Int) -> AyuGramPythonObject?).self)
        self.stringBytes = try load("PyUnicode_AsUTF8AndSize", (@convention(c) (AyuGramPythonObject?, UnsafeMutablePointer<Int>?) -> UnsafePointer<CChar>?).self)
        self.bytesContent = try load("PyBytes_AsStringAndSize", (@convention(c) (AyuGramPythonObject?, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?, UnsafeMutablePointer<Int>?) -> Int32).self)
        self.filePath = try load("PyOS_FSPath", (@convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.newTuple = try load("PyTuple_New", (@convention(c) (Int) -> AyuGramPythonObject?).self)
        self.setTupleItem = try load("PyTuple_SetItem", (@convention(c) (AyuGramPythonObject?, Int, AyuGramPythonObject?) -> Int32).self)
        self.tupleItem = try load("PyTuple_GetItem", (@convention(c) (AyuGramPythonObject?, Int) -> AyuGramPythonObject?).self)
        self.tupleSize = try load("PyTuple_Size", (@convention(c) (AyuGramPythonObject?) -> Int).self)
        self.callObject = try load("PyObject_CallObject", (@convention(c) (AyuGramPythonObject?, AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.attribute = try load("PyObject_GetAttrString", (@convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?) -> AyuGramPythonObject?).self)
        self.describe = try load("PyObject_Str", (@convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.objectType = try load("PyObject_Type", (@convention(c) (AyuGramPythonObject?) -> AyuGramPythonObject?).self)
        self.typeFlags = try load("PyType_GetFlags", (@convention(c) (AyuGramPythonObject?) -> UInt).self)
        self.longValue = try load("PyLong_AsLongLong", (@convention(c) (AyuGramPythonObject?) -> Int64).self)
        self.unsignedValue = try load("PyLong_AsUnsignedLong", (@convention(c) (AyuGramPythonObject?) -> UInt).self)
        self.decrease = try load("Py_DecRef", (@convention(c) (AyuGramPythonObject?) -> Void).self)
        self.errorOccurred = try load("PyErr_Occurred", (@convention(c) () -> AyuGramPythonObject?).self)
        self.errorClear = try load("PyErr_Clear", (@convention(c) () -> Void).self)
        self.errorSet = try load("PyErr_SetString", (@convention(c) (AyuGramPythonObject?, UnsafePointer<CChar>?) -> Void).self)
        self.errorFetch = try load("PyErr_Fetch", (@convention(c) (UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?) -> Void).self)
        self.errorNormalize = try load("PyErr_NormalizeException", (@convention(c) (UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?, UnsafeMutablePointer<AyuGramPythonObject?>?) -> Void).self)
        self.interruptThread = try load("PyThreadState_SetAsyncExc", (@convention(c) (UInt, AyuGramPythonObject?) -> Int32).self)
        self.systemExit = try object("PyExc_SystemExit")
        self.permissionError = try object("PyExc_PermissionError")
    }

    private static func wide(_ text: String) -> Wide {
        let scalars = Array(text.unicodeScalars)
        let result = Wide.allocate(capacity: scalars.count + 1)
        for (index, scalar) in scalars.enumerated() {
            result[index] = Int32(bitPattern: scalar.value)
        }
        result[scalars.count] = 0
        return result
    }

    func start(program: String, search: [String]) throws {
        for name in ["Py_IsolatedFlag", "Py_NoSiteFlag", "Py_IgnoreEnvironmentFlag", "Py_DontWriteBytecodeFlag", "Py_NoUserSiteDirectory", "Py_UTF8Mode"] {
            guard let address = dlsym(self.handle, name) else {
                throw Failure(text: name + " is missing from the library")
            }
            address.storeBytes(of: 1, as: Int32.self)
        }
        self.setProgramName(AyuGramPythonLibrary.wide(program))
        self.setPath(AyuGramPythonLibrary.wide(search.joined(separator: ":")))
        self.initialize(0)
        let executable = self.string(program)
        let _ = self.setSystemObject("executable", executable)
        self.decrease(executable)
    }

    func audit(_ hook: @escaping AuditHook) -> Bool {
        return self.addAuditHook(hook, nil) == 0
    }

    func module(_ name: String, functions: [(String, Function)]) throws {
        guard let module = self.addModule(name), let values = self.moduleDictionary(module) else {
            throw self.failure()
        }
        let stride = 32
        let table = UnsafeMutableRawPointer.allocate(byteCount: stride * functions.count, alignment: 8)
        table.initializeMemory(as: UInt8.self, repeating: 0, count: stride * functions.count)
        for (index, item) in functions.enumerated() {
            let entry = table + stride * index
            entry.storeBytes(of: UnsafePointer(strdup(item.0)), as: UnsafePointer<CChar>?.self)
            entry.storeBytes(of: item.1, toByteOffset: 8, as: Function.self)
            entry.storeBytes(of: 1, toByteOffset: 16, as: Int32.self)
            guard let function = self.newFunction(entry, nil, nil) else {
                throw self.failure()
            }
            let result = self.setDictionaryItem(values, item.0, function)
            self.decrease(function)
            guard result == 0 else {
                throw self.failure()
            }
        }
    }

    func importModule(_ name: String) throws -> AyuGramPythonObject {
        guard let module = self.importModuleFunction(name) else {
            throw self.failure()
        }
        return module
    }

    func member(_ name: String, of object: AyuGramPythonObject) throws -> AyuGramPythonObject {
        guard let value = self.attribute(object, name) else {
            throw self.failure()
        }
        return value
    }

    func call(_ function: AyuGramPythonObject, _ arguments: [String]) throws {
        guard let tuple = self.newTuple(arguments.count) else {
            throw self.failure()
        }
        defer {
            self.decrease(tuple)
        }
        for (index, argument) in arguments.enumerated() {
            guard let value = self.string(argument), self.setTupleItem(tuple, index, value) == 0 else {
                throw self.failure()
            }
        }
        guard let result = self.callObject(function, tuple) else {
            throw self.failure()
        }
        self.decrease(result)
    }

    func locked<T>(_ body: () throws -> T) rethrows -> T {
        let state = self.ensureFunction()
        defer {
            self.releaseFunction(state)
        }
        return try body()
    }

    func unlocked<T>(_ body: () -> T) -> T {
        let state = self.saveThreadFunction()
        let result = body()
        self.restoreThreadFunction(state)
        return result
    }

    func detach() {
        let _ = self.saveThreadFunction()
    }

    func string(_ text: String) -> AyuGramPythonObject? {
        var text = text
        return text.withUTF8 { buffer in
            guard let base = buffer.baseAddress else {
                return self.newString("", 0)
            }
            return base.withMemoryRebound(to: CChar.self, capacity: buffer.count) { self.newString($0, buffer.count) }
        }
    }

    func text(_ value: AyuGramPythonObject?) -> String? {
        var count = 0
        guard let value, let bytes = self.stringBytes(value, &count) else {
            return nil
        }
        return bytes.withMemoryRebound(to: UInt8.self, capacity: count) { String(decoding: UnsafeBufferPointer(start: $0, count: count), as: UTF8.self) }
    }

    func item(_ tuple: AyuGramPythonObject?, _ index: Int) -> AyuGramPythonObject? {
        return self.tupleItem(tuple, index)
    }

    func count(_ tuple: AyuGramPythonObject?) -> Int {
        return self.tupleSize(tuple)
    }

    enum Kind {
        case text
        case bytes
        case number
        case other
    }

    func kind(_ value: AyuGramPythonObject?) -> Kind {
        guard let value, let type = self.objectType(value) else {
            return .other
        }
        let flags = self.typeFlags(type)
        self.decrease(type)
        if flags & (1 << 28) != 0 {
            return .text
        }
        if flags & (1 << 27) != 0 {
            return .bytes
        }
        if flags & (1 << 24) != 0 {
            return .number
        }
        return .other
    }

    func number(_ value: AyuGramPythonObject?) -> Int64? {
        guard self.kind(value) == .number else {
            return nil
        }
        let result = self.longValue(value)
        if result == -1, self.errorOccurred() != nil {
            self.errorClear()
            return nil
        }
        return result
    }

    func path(_ value: AyuGramPythonObject?) -> String? {
        switch self.kind(value) {
        case .text:
            guard let result = self.text(value) else {
                self.errorClear()
                return nil
            }
            return result
        case .bytes:
            var bytes: UnsafeMutablePointer<CChar>?
            var count = 0
            guard self.bytesContent(value, &bytes, &count) == 0, let bytes else {
                self.errorClear()
                return nil
            }
            return bytes.withMemoryRebound(to: UInt8.self, capacity: count) { String(decoding: UnsafeBufferPointer(start: $0, count: count), as: UTF8.self) }
        case .number:
            return nil
        case .other:
            guard let converted = self.filePath(value) else {
                self.errorClear()
                return nil
            }
            defer {
                self.decrease(converted)
            }
            return self.kind(converted) == .other ? nil : self.path(converted)
        }
    }

    func interrupt(_ value: AyuGramPythonObject?) {
        let identifier = self.unsignedValue(value)
        if self.errorOccurred() != nil {
            self.errorClear()
            return
        }
        let _ = self.interruptThread(identifier, self.systemExit)
    }

    func refuse(_ text: String) {
        self.errorSet(self.permissionError, text)
    }

    func failure() -> Failure {
        var type: AyuGramPythonObject?
        var value: AyuGramPythonObject?
        var trace: AyuGramPythonObject?
        self.errorFetch(&type, &value, &trace)
        self.errorNormalize(&type, &value, &trace)
        defer {
            self.errorClear()
            for item in [type, value, trace] where item != nil {
                self.decrease(item)
            }
        }
        var parts: [String] = []
        if let type, let name = self.attribute(type, "__name__") {
            parts.append(self.text(name) ?? "error")
            self.decrease(name)
        }
        if let value, let detail = self.describe(value) {
            if let text = self.text(detail), !text.isEmpty {
                parts.append(text)
            }
            self.decrease(detail)
        }
        return Failure(text: parts.isEmpty ? "unknown error" : parts.joined(separator: ": "))
    }
}
