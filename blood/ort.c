// Single-threaded stdio/CLI adapter. Only the ORT session lives across calls.
#include "onnxruntime_c_api.h"
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>

static const OrtApi *api;
static OrtEnv *env;
static OrtSession *session;
static OrtMemoryInfo *cpu;
static void *library;
static char *loaded;
static int cleanup_registered;

static void close_model(void) {
    if (cpu) api->ReleaseMemoryInfo(cpu);
    if (session) api->ReleaseSession(session);
    if (env) api->ReleaseEnv(env);
    free(loaded);
    cpu = NULL; session = NULL; env = NULL; loaded = NULL;
}
#define CHECK(expr) do { OrtStatus *status = (expr); if (status) { api->ReleaseStatus(status); goto cleanup; } } while (0)

int32_t cortex_model(const uint8_t *path, size_t n) {
    if (!n || n > 4096 || memchr(path, 0, n)) return 0;
    if (loaded && strlen(loaded) == n && !memcmp(path, loaded, n)) return 1;
    close_model();
    if (!library) {
        const char *lib = getenv("CORTEX_ORT_LIB");
#ifdef __APPLE__
        if (!lib) lib = "libonnxruntime.dylib";
#else
        if (!lib) lib = "libonnxruntime.so.1";
#endif
        library = dlopen(lib, RTLD_NOW | RTLD_LOCAL);
        if (!library) return 0;
    }
    const OrtApiBase *(*get_base)(void) = dlsym(library, "OrtGetApiBase");
    if (!get_base || !(api = get_base()->GetApi(ORT_API_VERSION))) return 0;
    int ok = 0;
    OrtSessionOptions *options = NULL;
    loaded = malloc(n + 1);
    if (!loaded) return 0;
    memcpy(loaded, path, n); loaded[n] = 0;
    CHECK(api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "cortex", &env));
    CHECK(api->CreateSessionOptions(&options));
    CHECK(api->SetIntraOpNumThreads(options, 2));
    CHECK(api->SetInterOpNumThreads(options, 1));
    CHECK(api->CreateSession(env, loaded, options, &session));
    CHECK(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &cpu));
    // ORT registers C++ static destructors lazily during session creation.
    // Register last so we release the session before those mutexes disappear.
    if (!cleanup_registered) {
        if (atexit(close_model) != 0) goto cleanup;
        cleanup_registered = 1;
    }
    ok = 1;
cleanup:
    if (options) api->ReleaseSessionOptions(options);
    if (!ok) close_model();
    return ok;
}

int32_t cortex_cls(const uint64_t *ids, size_t n, float *result, size_t dim) {
    if (!session || n < 2 || n > 512 || dim != 384) return 0;
    int64_t input[3][512] = {0}, shape[] = {1, (int64_t)n}, dims[3];
    for (size_t i = 0; i < n; ++i) { input[0][i] = ids[i]; input[1][i] = 1; }
    const char *names[] = {"input_ids", "attention_mask", "token_type_ids"};
    const char *output = "last_hidden_state";
    OrtValue *inputs[3] = {0}, *value = NULL;
    OrtTensorTypeAndShapeInfo *info = NULL;
    ONNXTensorElementDataType type;
    size_t rank;
    void *data = NULL;
    int ok = 0;
    for (int i = 0; i < 3; ++i)
        CHECK(api->CreateTensorWithDataAsOrtValue(cpu, input[i], n * sizeof(int64_t), shape, 2,
                                                  ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &inputs[i]));
    CHECK(api->Run(session, NULL, names, (const OrtValue *const *)inputs, 3, &output, 1, &value));
    CHECK(api->GetTensorTypeAndShape(value, &info));
    CHECK(api->GetTensorElementType(info, &type));
    CHECK(api->GetDimensionsCount(info, &rank));
    if (type != ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT || rank != 3) goto cleanup;
    CHECK(api->GetDimensions(info, dims, 3));
    if (dims[0] != 1 || dims[1] != (int64_t)n || dims[2] != 384) goto cleanup;
    CHECK(api->GetTensorMutableData(value, &data));
    memcpy(result, data, dim * sizeof(float));
    ok = 1;
cleanup:
    if (info) api->ReleaseTensorTypeAndShapeInfo(info);
    if (value) api->ReleaseValue(value);
    for (int i = 0; i < 3; ++i) if (inputs[i]) api->ReleaseValue(inputs[i]);
    return ok;
}
