#!/usr/bin/env bash
# يصرّف الأجزاء التي لا تعتمد على أندرويد (LockPolicy, FrameLine) بمصرّف Kotlin المرفق مع Gradle،
# ويشغّل PureCheck، ثم يعيد توليد capture_app/samples/kotlin_frame_lines.jsonl.
# الاستعمال:  GRADLE_LIB=/opt/gradle-8.14.3/lib bash capture_app/tools/verify_pure_kotlin.sh
set -euo pipefail
L=${GRADLE_LIB:?set GRADLE_LIB to <gradle>/lib}; R=$(cd "$(dirname "$0")/.." && pwd); S=$R/app/src/main/java/com/eyescreening/capture
T=$(mktemp -d)
java -cp "$L/kotlin-compiler-embeddable-2.0.21.jar:$L/kotlin-stdlib-2.0.21.jar:$L/kotlin-reflect-2.0.21.jar:$L/kotlin-script-runtime-2.0.21.jar:$L/trove4j-1.0.20200330.jar:$L/annotations-24.0.1.jar:$L/kotlinx-coroutines-core-jvm-1.6.4.jar:$L/kotlin-daemon-embeddable-2.0.21.jar" \
  org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -cp "$L/kotlin-stdlib-2.0.21.jar" -d "$T" "$S/LockPolicy.kt" "$S/FrameLine.kt" "$S/LiveQuality.kt" "$S/AuditChain.kt" "$S/SessionCrypto.kt" "$S/ProbeMath.kt" "$R/tools/PureCheck.kt"
java -cp "$T:$L/kotlin-stdlib-2.0.21.jar" PureCheckKt > "$R/samples/kotlin_frame_lines.jsonl"
java -cp "$T:$L/kotlin-stdlib-2.0.21.jar" PureCheckKt "$R/samples"
