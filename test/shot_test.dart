import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:openpelo/widgets/app_list_widget.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:openpelo/models/apk_metadata.dart';
import 'package:openpelo/models/app_model.dart';
import 'package:openpelo/models/device_model.dart';
import 'package:openpelo/models/installed_app_model.dart';
import 'package:openpelo/providers/app_provider.dart';
import 'package:openpelo/screens/guided_setup_wizard_screen.dart';
import 'package:openpelo/services/adb_service.dart';
import 'package:openpelo/services/config_service.dart';
import 'package:openpelo/services/usb_diagnostics.dart';
import 'package:openpelo/theme/app_theme.dart';

class _ChooseAppsAdb extends AdbService {
  _ChooseAppsAdb() : super(onLog: (_, _) {});

  bool failInstalledQuery = false;
  List<InstalledAppModel> installedPackages = [
    const InstalledAppModel(
      packageName: 'android',
      label: 'Android System',
      isSystemApp: true,
    ),
  ];
  List<Map<String, String>> launchers = [
    {
      'package': 'com.onepeloton.Launcher',
      'component': 'com.onepeloton.Launcher/.MainActivity',
      'label': 'Peloton',
    },
  ];

  @override
  Future<List<InstalledAppModel>> catalogInstalledApps(String serial) async {
    if (failInstalledQuery) {
      throw StateError('ADB package scan failed');
    }
    return installedPackages;
  }

  @override
  Future<List<Map<String, String>>> getInstalledLaunchers(String serial) async {
    return launchers;
  }
}

class _TestConfigService extends ConfigService {
  _TestConfigService(this.sources);
  final Map<String, AppModel> sources;

  @override
  Future<Map<String, AppModel>> loadApps() async => sources;
}

AppModel _makeApp(
  String name, {
  required String category,
  required String packageId,
  String? recommendationId,
  int priority = 0,
  int versionCode = 10,
}) => AppModel(
  name: name,
  description: '$name description',
  url: 'https://example.org/$name.apk',
  category: category,
  packageId: packageId,
  recommendationId: recommendationId,
  recommendationPriority: priority,
  metadata: ApkMetadata(
    minSdk: 24,
    nativeAbis: const [],
    packageId: packageId,
    versionCode: versionCode,
    versionName: '1.$versionCode',
  ),
);

Map<String, AppModel> _sampleCatalog() => {
  'Lawnchair Launcher': _makeApp(
    'Lawnchair Launcher',
    category: 'Launchers',
    packageId: 'app.lawnchair',
  ),
  'Bike Studio': _makeApp(
    'Bike Studio',
    category: 'Launchers',
    packageId: 'io.github.jimbasilio.bikestudio',
    recommendationId: 'bike-studio',
  ),
  'SmartSpin2k': _makeApp(
    'SmartSpin2k',
    category: 'Fitness',
    packageId: 'com.ss2k.companion',
    recommendationId: 'smartspin2k',
  ),
  'Grupetto': _makeApp(
    'Grupetto',
    category: 'Fitness',
    packageId: 'com.spop.poverlay',
    recommendationId: 'grupetto',
  ),
  'QZ Peloton Bike Nightly': _makeApp(
    'QZ Peloton Bike Nightly',
    category: 'Fitness',
    packageId: 'org.cagnulen.qdomyoszwift',
  ),
  'QZ Peloton Bike+ Nightly': _makeApp(
    'QZ Peloton Bike+ Nightly',
    category: 'Fitness',
    packageId: 'org.cagnulen.qdomyoszwift',
  ),
  'Firefox': _makeApp(
    'Firefox',
    category: 'Browsers',
    packageId: 'org.mozilla.firefox',
    recommendationId: 'firefox',
    priority: 2,
  ),
};

DeviceModel _bike([String serial = 'BIKE1']) => DeviceModel(
  serial: serial,
  status: 'device',
  transport: 'usb',
  name: 'Peloton Bike+',
  manufacturer: 'Peloton',
  hardwareSerial: 'HW_BIKE_1',
  apiLevel: 30,
  supportedAbis: const ['arm64-v8a'],
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('shots', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final font = ByteData.sublistView(File('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf').existsSync() ? File(Platform.environment['SHOT_FONT']!).readAsBytesSync() : File(Platform.environment['SHOT_FONT']!).readAsBytesSync());
    for (final f in ['Ahem', 'Roboto', 'Segoe UI', 'FlutterTest']) {
      await (FontLoader(f)..addFont(Future.value(font))).load();
    }
    await (FontLoader('MaterialIcons')..addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'))).load();
    tester.view.devicePixelRatio = 1;
    final json = (jsonDecode(File('apps_config.json').readAsStringSync()) as Map)['apps'] as Map<String, dynamic>;
    var code = 10;
    final catalog = <String, AppModel>{
      for (final e in json.entries)
        e.key: AppModel.fromJson(e.key, e.value).withProbe(
          ApkMetadata(minSdk: 24, nativeAbis: const [], packageId: e.value['package_id'] ?? 'x.${e.key.hashCode}', versionCode: code, versionName: '1.0'),
          'https://example.org/a.apk'),
    };
    Directory('shots').createSync();
    final key = GlobalKey();
    Future<void> shot(String name) async {
      final b = key.currentContext!.findRenderObject() as RenderRepaintBoundary;
      await tester.runAsync(() async {
        final i = await b.toImage(pixelRatio: 1.25);
        final p = await i.toByteData(format: ui.ImageByteFormat.png);
        File('shots/$name.png').writeAsBytesSync(p!.buffer.asUint8List());
      });
    }
    Future<AppProvider> make() async {
      final p = AppProvider(adbService: _ChooseAppsAdb(), configService: _TestConfigService(catalog));
      final b = _bike();
      p.devices = [b];
      p.selectedDevice = b;
      p.availableApps = Map.of(catalog);
      await p.refreshInstalledApps();
      return p;
    }
    for (final (name, w, dark) in [('list', 1000.0, false), ('list-dark', 1000.0, true), ('list-phone', 380.0, false)]) {
      for (final cat in ['Fitness', 'Media & streaming', 'Launchers']) {
        tester.view.physicalSize = Size(w, name == 'list-phone' ? 1500 : 1000);
        final p = await make();
        p.setAppCategory(cat);
        await tester.pumpWidget(RepaintBoundary(key: key, child: ChangeNotifierProvider<AppProvider>.value(value: p, child: MaterialApp(debugShowCheckedModeBanner: false, theme: dark ? AppTheme.dark : AppTheme.light, home: Scaffold(body: AppListWidget(onConfirmReinstall: (_) async => false))))));
        await tester.pumpAndSettle();
        await shot('$name-${cat.split(' ').first}');
      }
    }
    for (final w in [1000.0, 400.0]) {
      tester.view.physicalSize = Size(w, 1400);
      final p = await make();
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(RepaintBoundary(key: key, child: ChangeNotifierProvider<AppProvider>.value(value: p, child: MaterialApp(debugShowCheckedModeBanner: false, theme: AppTheme.light, home: const GuidedSetupWizardScreen()))));
      await tester.pumpAndSettle();
      await shot('wizard-${w.toInt()}');
    }
    await tester.pumpWidget(const SizedBox());
  });
}
