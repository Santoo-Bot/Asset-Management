package id.perusahaan.asetga.ui.feature.users

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PersonAdd
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.TextButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import kotlinx.coroutines.launch
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Checkbox
import androidx.compose.material3.TriStateCheckbox
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.state.ToggleableState
import id.perusahaan.asetga.domain.model.Access
import id.perusahaan.asetga.domain.model.AppModule
import id.perusahaan.asetga.domain.model.PermissionEdits
import id.perusahaan.asetga.domain.model.Permissions
import id.perusahaan.asetga.domain.model.Role
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_FULL_NAME
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_PASSWORD
import id.perusahaan.asetga.domain.security.CredentialRules.FIELD_USERNAME
import id.perusahaan.asetga.ui.components.AppTopBar
import id.perusahaan.asetga.ui.components.ErrorBanner
import id.perusahaan.asetga.ui.components.FormTextField
import id.perusahaan.asetga.ui.components.PasswordField
import id.perusahaan.asetga.ui.components.REAUTH_LABEL
import id.perusahaan.asetga.ui.components.ReauthViewModel
import id.perusahaan.asetga.ui.components.StatusChip
import id.perusahaan.asetga.ui.theme.AppTheme

@Composable
fun UsersScreen(onBack: () -> Unit, vm: UsersViewModel = hiltViewModel()) {
    val users by vm.users.collectAsStateWithLifecycle()
    val editor by vm.editor.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(vm) { vm.messages.collect { snackbar.showSnackbar(it) } }

    Scaffold(
        topBar = { AppTopBar("Pengguna & hak akses", onBack = onBack) },
        snackbarHost = { SnackbarHost(snackbar) },
        floatingActionButton = {
            if (vm.canCreate) {
                ExtendedFloatingActionButton(
                    onClick = vm::openNew,
                    icon = { Icon(Icons.Filled.PersonAdd, contentDescription = null) },
                    text = { Text("Tambah pengguna") },
                )
            }
        },
    ) { padding ->
        LazyColumn(Modifier.padding(padding), contentPadding = PaddingValues(bottom = 96.dp)) {
            items(users, key = { it.id }) { u ->
                ListItem(
                    modifier = Modifier.clickable(enabled = vm.canUpdate || vm.canDelete) { vm.openEdit(u) },
                    headlineContent = { Text(u.fullName + if (u.id == vm.currentUserId) " (Anda)" else "") },
                    supportingContent = { Text("@${u.username}") },
                    trailingContent = {
                        val status = AppTheme.status
                        if (u.isActive) {
                            StatusChip(u.roleLabel, MaterialTheme.colorScheme.primaryContainer, MaterialTheme.colorScheme.onPrimaryContainer)
                        } else {
                            StatusChip("Nonaktif", status.dangerContainer, status.onDangerContainer)
                        }
                    },
                )
                HorizontalDivider()
            }
        }
    }

    editor?.let {
        UserEditorSheet(
            it,
            isSelf = it.existing?.id == vm.currentUserId,
            canSave = if (it.existing == null) vm.canCreate else vm.canUpdate,
            canDelete = vm.canDelete,
            onChange = vm::update,
            onSelectRole = vm::selectRole,
            onToggle = vm::togglePermission,
            onToggleModule = vm::toggleModule,
            onToggleAccess = vm::toggleAccess,
            onSave = vm::save,
            onDelete = vm::delete,
            onDismiss = vm::close,
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun UserEditorSheet(
    s: UserEditorState,
    isSelf: Boolean,
    canSave: Boolean,
    canDelete: Boolean,
    onChange: ((UserEditorState) -> UserEditorState) -> Unit,
    onSelectRole: (Role) -> Unit,
    onToggle: (AppModule, Access) -> Unit,
    onToggleModule: (AppModule) -> Unit,
    onToggleAccess: (Access) -> Unit,
    onSave: () -> Unit,
    onDelete: () -> Unit,
    onDismiss: () -> Unit,
) {
    var confirmDelete by remember { mutableStateOf(false) }
    var password by remember { mutableStateOf("") }
    var passwordError by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val reauth: ReauthViewModel = hiltViewModel()
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).imePadding().navigationBarsPadding().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(if (s.existing == null) "Tambah pengguna" else "Ubah pengguna", style = MaterialTheme.typography.titleLarge)
            FormTextField(
                s.username, { v -> onChange { it.copy(username = v.lowercase().trim()) } }, "Username",
                required = true, enabled = s.existing == null, error = s.errors[FIELD_USERNAME],
            )
            FormTextField(s.fullName, { v -> onChange { it.copy(fullName = v) } }, "Nama lengkap", required = true, error = s.errors[FIELD_FULL_NAME])
            Text("Peran (templat hak akses)", style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Role.entries.forEach { r ->
                    FilterChip(selected = s.role == r && !s.isCustom, onClick = { onSelectRole(r) }, label = { Text(r.label) })
                }
                if (s.isCustom) FilterChip(selected = true, onClick = {}, label = { Text("Kustom") })
            }
            Text(
                if (s.isCustom) "Hak akses diubah dari templat ${s.role.label}. Pilih peran untuk kembali ke templat." else roleDescription(s.role),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(4.dp))
            Text("Hak akses per modul", style = MaterialTheme.typography.labelLarge)
            PermissionGrid(s.permissions, onToggle, onToggleModule, onToggleAccess)
            PasswordField(
                s.password, { v -> onChange { it.copy(password = v) } },
                if (s.existing == null) "Kata sandi awal" else "Atur ulang kata sandi (opsional)",
                error = s.errors[FIELD_PASSWORD], supporting = "Minimal 8 karakter, berisi huruf dan angka",
            )
            s.message?.let { ErrorBanner(it) }
            Spacer(Modifier.height(8.dp))
            if (canSave) {
                Button(onClick = onSave, enabled = !s.saving, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                    Text(if (s.saving) "Menyimpan…" else "Simpan")
                }
            }
            if (s.existing != null && !isSelf && canDelete) {
                if (confirmDelete) {
                    ErrorBanner("Hapus akun ${s.existing.fullName} secara permanen? Pengguna ini tidak bisa masuk lagi.")
                    PasswordField(password, { password = it; passwordError = null }, REAUTH_LABEL, error = passwordError)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        TextButton(
                            enabled = password.isNotEmpty(),
                            onClick = {
                                scope.launch {
                                    passwordError = reauth.verify(password)
                                    if (passwordError == null) onDelete()
                                }
                            },
                        ) { Text("Ya, hapus permanen", color = MaterialTheme.colorScheme.error) }
                        TextButton(onClick = { confirmDelete = false; password = ""; passwordError = null }) { Text("Batal") }
                    }
                } else {
                    OutlinedButton(onClick = { confirmDelete = true }, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                        Text("Hapus pengguna", color = MaterialTheme.colorScheme.error)
                    }
                }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}

private fun roleDescription(role: Role) = when (role) {
    Role.ADMIN -> "Akses penuh ke semua modul. Centang di bawah bisa diubah."
    Role.STAFF -> "Lihat, tambah, dan ubah data operasional; tanpa hapus, master data, pengguna, dan backup."
    Role.VIEWER -> "Hanya dapat melihat data."
}

/**
 * Tabel checkbox hak akses: baris = modul, kolom = Lihat / Tambah / Ubah / Hapus.
 * Kotak di bawah judul kolom = centang kolom itu di semua modul; ketuk nama modul = centang semua akses modul itu.
 * Akses yang tidak berlaku di suatu modul tidak diberi kotak.
 */
@Composable
private fun PermissionGrid(
    p: Permissions,
    onToggle: (AppModule, Access) -> Unit,
    onToggleModule: (AppModule) -> Unit,
    onToggleAccess: (Access) -> Unit,
) {
    val cell = 52.dp
    Column(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Modul", style = MaterialTheme.typography.labelMedium, modifier = Modifier.weight(1f))
            Access.entries.forEach { a ->
                Column(Modifier.width(cell), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(a.label, style = MaterialTheme.typography.labelSmall)
                    TriStateCheckbox(
                        state = when (PermissionEdits.accessState(p, a)) {
                            0 -> ToggleableState.Off
                            1 -> ToggleableState.Indeterminate
                            else -> ToggleableState.On
                        },
                        onClick = { onToggleAccess(a) },
                        modifier = Modifier.semantics { contentDescription = "${a.label} semua modul" },
                    )
                }
            }
        }
        HorizontalDivider()
        AppModule.entries.forEach { m ->
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text(
                    m.label,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.weight(1f).clickable { onToggleModule(m) }.padding(vertical = 12.dp),
                )
                Access.entries.forEach { a ->
                    Box(Modifier.width(cell), contentAlignment = Alignment.Center) {
                        if (a in m.accesses) {
                            Checkbox(
                                checked = p.can(m, a),
                                onCheckedChange = { onToggle(m, a) },
                                modifier = Modifier.semantics { contentDescription = "${a.label} ${m.label}" },
                            )
                        }
                    }
                }
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))
        }
        Text(
            "Ketuk nama modul untuk mencentang semua aksesnya. Tambah, Ubah, dan Hapus otomatis ikut mencentang Lihat.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
}
