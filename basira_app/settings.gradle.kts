pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = "basira"
include(":app")
include(":capture")        // وحدة التصوير الأصلية: مصادر capture_app نفسها بلا نسخ (docs/final_design_spec.md §13)
