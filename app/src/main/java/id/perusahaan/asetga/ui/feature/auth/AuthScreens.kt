package id.perusahaan.asetga.ui.feature.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.Inventory2
import androidx.compose.material.icons.outlined.Assignment
import androidx.compose.material.icons.outlined.Build
import androidx.compose.material.icons.outlined.Chair
import androidx.compose.material.icons.outlined.DesktopWindows
import androidx.compose.material.icons.outlined.Inventory2
import androidx.compose.material.icons.outlined.Laptop
import androidx.compose.material.icons.outlined.Print
import androidx.compose.material.icons.outlined.QrCode2
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.BiasAlignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import id.perusahaan.asetga.domain.model.User
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_CONFIRM
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_FULL_NAME
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_PASSWORD
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_USERNAME
import id.perusahaan.asetga.ui.components.FormTextField
import id.perusahaan.asetga.ui.components.PasswordField
import id.perusahaan.asetga.ui.theme.AppTheme
import id.perusahaan.asetga.ui.theme.BrandColors
import id.perusahaan.asetga.ui.theme.LightStatusBarIcons
import id.perusahaan.asetga.util.Copyright

@Composable
private fun AuthLayout(
    title: String,
    description: String?,
    actionText: String,
    loading: Boolean,
    onAction: () -> Unit,
    message: String?,
    content: @Composable () -> Unit,
) {
    Scaffold(
        // Panel biru menempati area status bar; inset diatur sendiri oleh BrandHeader & AuthFooter.
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = { AuthFooter(actionText, onAction, loading = loading, modifier = Modifier.imePadding()) },
    ) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState()),
        ) {
            BrandHeader()
            Column(Modifier.padding(horizontal = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(
                    title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold,
                    textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth(),
                )
                if (description != null) {
                    Text(
                        description, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth(),
                    )
                }
                Spacer(Modifier.height(4.dp))
                content()
                if (message != null) {
                    Text(message, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

/** Ikon garis aset & inventaris yang samar di latar panel biru (posisi relatif terhadap panel). */
private val IllustrationIcons = listOf(
    Triple(Icons.Outlined.Laptop, BiasAlignment(-0.88f, -0.62f), 34),
    Triple(Icons.Outlined.QrCode2, BiasAlignment(0.86f, -0.58f), 30),
    Triple(Icons.Outlined.Inventory2, BiasAlignment(-0.62f, 0.10f), 28),
    Triple(Icons.Outlined.Assignment, BiasAlignment(0.64f, 0.05f), 28),
    Triple(Icons.Outlined.Chair, BiasAlignment(-0.90f, 0.86f), 30),
    Triple(Icons.Outlined.Print, BiasAlignment(0.90f, 0.84f), 30),
    Triple(Icons.Outlined.DesktopWindows, BiasAlignment(-0.30f, 0.95f), 24),
    Triple(Icons.Outlined.Build, BiasAlignment(0.32f, 0.95f), 22),
)

/** Panel merek biru di atas layar masuk: ilustrasi aset & inventaris samar, logo, nama aplikasi, dan subjudul. */
@Composable
private fun BrandHeader() {
    if (!AppTheme.isDark) LightStatusBarIcons()
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(bottomStart = 28.dp, bottomEnd = 28.dp))
            .background(Brush.verticalGradient(listOf(BrandColors.BcaNavy, BrandColors.BcaBlue)))
            .statusBarsPadding(),
    ) {
        IllustrationIcons.forEach { (icon, align, size) ->
            Icon(
                icon, contentDescription = null, tint = Color.White.copy(alpha = 0.16f),
                modifier = Modifier.align(align).padding(12.dp).size(size.dp),
            )
        }
        Column(
            Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, top = 36.dp, bottom = 32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                Modifier.size(64.dp).background(Color.White, MaterialTheme.shapes.large),
                contentAlignment = Alignment.Center,
            ) {
                Icon(Icons.Filled.Inventory2, contentDescription = null, tint = BrandColors.BcaBlue, modifier = Modifier.size(36.dp))
            }
            Spacer(Modifier.height(14.dp))
            Text("Aset GA", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, color = Color.White)
            Spacer(Modifier.height(4.dp))
            Text(
                "Sistem Manajemen Aset & Inventaris", style = MaterialTheme.typography.bodyMedium,
                color = Color.White.copy(alpha = 0.85f), textAlign = TextAlign.Center,
            )
        }
    }
    Spacer(Modifier.height(24.dp))
}

/** Bagian bawah layar masuk: tombol aksi (bila ada) dan hak cipta "© tahun Susanto". */
@Composable
private fun AuthFooter(
    actionText: String?,
    onAction: () -> Unit = {},
    enabled: Boolean = true,
    loading: Boolean = false,
    modifier: Modifier = Modifier,
) {
    Surface(tonalElevation = if (actionText != null) 3.dp else 0.dp, modifier = modifier.fillMaxWidth()) {
        Column(
            Modifier.navigationBarsPadding().padding(horizontal = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            if (actionText != null) {
                Button(
                    onClick = onAction,
                    enabled = enabled && !loading,
                    modifier = Modifier.padding(top = 12.dp).fillMaxWidth().height(52.dp),
                ) {
                    if (loading) {
                        CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp, color = MaterialTheme.colorScheme.onPrimary)
                    } else {
                        Text(actionText)
                    }
                }
            }
            // Hak cipta di kiri bawah, sedikit lebih besar.
            Text(
                Copyright.text(), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Start, modifier = Modifier.fillMaxWidth().padding(vertical = 10.dp),
            )
        }
    }
}

@Composable
fun SetupAdminScreen(vm: AuthViewModel = hiltViewModel()) {
    val state by vm.state.collectAsStateWithLifecycle()
    var fullName by rememberSaveable { mutableStateOf("") }
    var username by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    val submit = { vm.setupAdmin(fullName, username, password, confirm) }

    AuthLayout(
        title = "Selamat datang di Aset GA",
        description = "Buat akun Admin GA pertama. Akun ini dipakai untuk mengelola pengguna dan master data.",
        actionText = "Buat akun Admin",
        loading = state.loading,
        onAction = submit,
        message = state.message.takeIf { state.fieldErrors.isEmpty() },
    ) {
        FormTextField(
            fullName, { fullName = it }, "Nama lengkap", required = true, error = state.fieldErrors[FIELD_FULL_NAME],
            capitalization = KeyboardCapitalization.Words,
        )
        FormTextField(
            username, { username = it.lowercase().trim() }, "Username", required = true,
            error = state.fieldErrors[FIELD_USERNAME], supporting = "Huruf kecil, angka, titik, atau garis bawah",
        )
        PasswordField(password, { password = it }, "Kata sandi", error = state.fieldErrors[FIELD_PASSWORD], supporting = "Minimal 8 karakter, berisi huruf dan angka")
        PasswordField(confirm, { confirm = it }, "Ulangi kata sandi", error = state.fieldErrors[FIELD_CONFIRM], imeAction = ImeAction.Done, onImeAction = submit)
        Text(
            "Data aplikasi tersimpan di HP ini saja. Catat kata sandi Anda: jika hanya ada satu Admin dan kata sandinya lupa, tidak ada yang bisa mengatur ulang.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
fun LoginScreen(vm: AuthViewModel = hiltViewModel()) {
    val state by vm.state.collectAsStateWithLifecycle()
    var username by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    val submit = { vm.login(username, password) }

    AuthLayout(
        title = "Masuk ke Aset GA",
        description = null,
        actionText = "Masuk",
        loading = state.loading,
        onAction = submit,
        message = state.message,
    ) {
        FormTextField(username, { username = it.lowercase().trim() }, "Username")
        PasswordField(password, { password = it }, "Kata sandi", imeAction = ImeAction.Done, onImeAction = submit)
    }
}

@Composable
fun LockScreen(user: User, vm: AuthViewModel = hiltViewModel()) {
    val state by vm.state.collectAsStateWithLifecycle()
    val activity = LocalContext.current.findFragmentActivity()
    val deviceUnlockAvailable = remember(activity) { activity?.canUseDeviceUnlock() == true }
    var usePassword by rememberSaveable { mutableStateOf(!deviceUnlockAvailable && !user.hasPin) }
    var secret by remember { mutableStateOf("") }
    var deviceError by remember { mutableStateOf<String?>(null) }

    val promptDevice = {
        activity?.showUnlockPrompt(
            subtitle = "Masuk sebagai ${user.fullName}",
            onSuccess = vm::unlockWithDevice,
            onError = { deviceError = it },
        )
        Unit
    }
    LaunchedEffect(Unit) { if (deviceUnlockAvailable) promptDevice() }

    val submit = {
        if (usePassword) vm.unlockWithPassword(user, secret) else vm.unlockWithPin(user, secret)
        secret = ""
    }
    val showSecretField = usePassword || user.hasPin

    Scaffold(
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            AuthFooter(
                if (showSecretField) "Buka" else null, submit, enabled = secret.isNotEmpty(), loading = state.loading,
                modifier = Modifier.imePadding(),
            )
        },
    ) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState()),
        ) {
            BrandHeader()
            Column(
                Modifier.fillMaxWidth().padding(horizontal = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(
                    Modifier.size(72.dp).background(MaterialTheme.colorScheme.primaryContainer, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        user.fullName.take(1).uppercase(),
                        style = MaterialTheme.typography.headlineMedium,
                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                    )
                }
                Text("Halo, ${user.fullName}", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
                Text("Aplikasi terkunci", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.height(8.dp))

                if (deviceUnlockAvailable) {
                    OutlinedButton(onClick = promptDevice, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                        Icon(Icons.Filled.Fingerprint, contentDescription = null)
                        Spacer(Modifier.size(8.dp))
                        Text("Buka dengan biometrik / kunci layar")
                    }
                }
                if (showSecretField) {
                    if (usePassword) {
                        PasswordField(secret, { secret = it }, "Kata sandi", imeAction = ImeAction.Done, onImeAction = submit)
                    } else {
                        PasswordField(
                            secret, { if (it.length <= 8 && it.all(Char::isDigit)) secret = it }, "PIN aplikasi",
                            keyboardType = KeyboardType.NumberPassword, imeAction = ImeAction.Done, onImeAction = submit,
                        )
                    }
                }
                (state.message ?: deviceError)?.let { Text(it, color = MaterialTheme.colorScheme.error) }

                if (user.hasPin || deviceUnlockAvailable) {
                    TextButton(onClick = { usePassword = !usePassword; secret = "" }) {
                        Text(if (usePassword) (if (user.hasPin) "Gunakan PIN" else "Sembunyikan kata sandi") else "Masuk dengan kata sandi")
                    }
                }
                TextButton(onClick = vm::switchUser) { Text("Ganti pengguna") }
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}
