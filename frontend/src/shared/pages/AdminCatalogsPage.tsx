import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Edit3,
  Plus,
  Power,
  X,
} from "lucide-react";

import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { DepartmentAlertThresholdsManager } from "@/shared/components/DepartmentAlertThresholdsManager";
import { KpiTargetsManager } from "@/shared/components/KpiTargetsManager";
import { useToast } from "@/shared/components/ToastProvider";
import {
  BuyerMasterCatalogsManager,
  GeoCatalogsManager,
  UsersHrManager,
} from "@/shared/components/MasterCatalogsManager";
import { OpportunityMasterCatalogsManager } from "@/shared/components/OpportunityMasterCatalogsManager";
import {
  PaginationBar,
  TableScrollArea,
  useDefaultPageSize,
} from "@/shared/components/PaginationBar";
import {
  ROLE_LABELS,
  type DelegationAccessLevel,
  type Department,
  type PaginatedResponse,
  type RoleExportPolicy,
  type SalesGroup,
  type SystemSetting,
  type UserRole,
} from "@/shared/types/api";

interface DelegationGrantRow {
  id: string;
  grantee_user_id: string;
  access_level: DelegationAccessLevel;
  scope_type: string;
  purpose: string;
  starts_at: string;
  expires_at: string;
  status: string;
}

interface UserRow {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

interface AuditLogRow {
  id: string;
  occurred_at: string;
  actor_role: string;
  delegation_grant_id: string | null;
  module_name: string;
  entity_type: string;
  action: string;
  reason: string | null;
}

export type AdminTab =
  | "org"
  | "geo"
  | "buyer_masters"
  | "opp_masters"
  | "users"
  | "policies"
  | "dept_thresholds"
  | "delegations"
  | "audit";

const ADMIN_SECTION_META: Record<AdminTab, { title: string; subtitle: string }> = {
  org: {
    title: "Quản trị Nhóm & Phòng kinh doanh",
    subtitle: "Cấu trúc Nhóm A/B và các phòng kinh doanh độc lập về phân vùng dữ liệu",
  },
  geo: {
    title: "Quản trị Quốc gia & Thị trường",
    subtitle: "Danh mục quốc gia (ISO-2) tự động quy đổi sang Khu vực / Thị trường",
  },
  buyer_masters: {
    title: "Danh mục Khách hàng (Buyer)",
    subtitle: "Nguồn khách hàng, Loại khách hàng và Nhóm sản phẩm quan tâm",
  },
  opp_masters: {
    title: "Sản phẩm, Tỷ giá & Tài khoản nhận Deposit",
    subtitle: "Danh mục sản phẩm cụ thể, hạng mục chi phí xuất khẩu, tỷ giá quy đổi USD và tài khoản ngân hàng công ty",
  },
  users: {
    title: "Tài khoản & Biến động nhân sự",
    subtitle: "Tạo tài khoản, khóa/nghỉ việc, điều chuyển phòng và bảo toàn lịch sử dữ liệu",
  },
  policies: {
    title: "Ngưỡng hệ thống & Chính sách xuất dữ liệu",
    subtitle: "Chính sách xuất Excel/PDF theo vai trò và các tham số cấu hình động toàn công ty",
  },
  dept_thresholds: {
    title: "Tùy chỉnh ngưỡng cảnh báo cấp phòng",
    subtitle: "Trưởng phòng tùy chỉnh ngưỡng cảnh báo Cơ hội trong biên độ Min–Max do Giám đốc ban hành",
  },
  delegations: {
    title: "Ủy quyền Trợ lý Giám đốc",
    subtitle: "Cấp và thu hồi quyết định ủy quyền có thời hạn, phạm vi và nhật ký kiểm toán",
  },
  audit: {
    title: "Nhật ký hệ thống (Audit Log)",
    subtitle: "Tra cứu lịch sử thao tác nghiệp vụ, phê duyệt, xuất dữ liệu và quản trị kỹ thuật",
  },
};

const AUDIT_ACTION_LABELS: Record<string, string> = {
  "alert.status_updated": "Cập nhật trạng thái cảnh báo",
  "auth.entra_login": "Đăng nhập Microsoft 365",
  "auth.local_login": "Đăng nhập nội bộ",
  "auth.local_login_failed": "Đăng nhập thất bại",
  "auth.logout_all": "Đăng xuất toàn bộ phiên",
  "auth.refresh_token_reuse_detected": "Phát hiện tái sử dụng phiên cũ",
  "buyer.assigned": "Phân công phụ trách khách hàng",
  "buyer.created": "Tạo hồ sơ khách hàng",
  "buyer.employee_offboarded": "Chuyển chờ phân công lại (nhân sự nghỉ việc)",
  "buyer.employee_transferred": "Chuyển chờ phân công lại (nhân sự chuyển phòng)",
  "buyer.import_verified_update": "Bổ sung khách hàng từ nhập bảng tính",
  "buyer.merged": "Hợp nhất khách hàng trùng",
  "buyer.manager_handover": "Bàn giao danh mục khách hàng khi chuyển quản lý",
  "buyer.potential_adjusted": "Điều chỉnh mức tiềm năng",
  "buyer.potential_approved": "Duyệt mức tiềm năng",
  "buyer.potential_direct_updated": "Gán trực tiếp mức tiềm năng",
  "buyer.potential_proposal_cancelled": "Hủy đề xuất mức tiềm năng",
  "buyer.potential_proposed": "Đề xuất mức tiềm năng",
  "buyer.potential_rejected": "Từ chối đề xuất tiềm năng",
  "buyer.priority_revoked": "Thu hồi quyền ưu tiên khai thác",
  "buyer.reassigned": "Điều chuyển người phụ trách",
  "buyer.special_classification_changed": "Cập nhật phân loại đặc biệt khách hàng",
  "buyer.status_auto_has_opportunity": "Tự chuyển trạng thái có cơ hội kinh doanh",
  "buyer.status_changed": "Cập nhật trạng thái khách hàng",
  "buyer.status_request_approved": "Duyệt đề xuất trạng thái khách hàng",
  "buyer.status_request_cancelled": "Hủy đề xuất trạng thái khách hàng",
  "buyer.status_request_created": "Gửi đề xuất thay đổi trạng thái",
  "buyer.status_request_rejected": "Từ chối đề xuất trạng thái",
  "buyer.updated": "Cập nhật thông tin khách hàng",
  "buyer_activity.created": "Ghi nhận hoạt động chăm sóc",
  "buyer_activity.edited": "Chỉnh sửa nội dung tương tác",
  "buyer_activity.quality_adjusted": "Điều chỉnh mức độ tương tác",
  "buyer_contact.created": "Thêm người liên hệ",
  "buyer_contact.primary_changed": "Đổi người liên hệ chính",
  "buyer_contact.updated": "Cập nhật người liên hệ",
  "buyer_data.exported": "Xuất Excel danh sách khách hàng",
  "buyer_dispute.created": "Mở hồ sơ tranh chấp",
  "buyer_dispute.evidence_submitted": "Nộp bằng chứng tranh chấp",
  "buyer_dispute.resolved": "Chốt kết quả tranh chấp",
  "buyer_duplicate.dismissed": "Xác nhận không phải trùng lặp",
  "buyer_import.confirmed": "Xác nhận nhập dữ liệu bảng tính",
  "buyer_import.uploaded_preview": "Tải tệp xem trước nhập bảng tính",
  "buyer_master.auto_relinked_and_merged": "Tự động liên kết & gộp Master Buyer mồ côi",
  "buyer_master.created": "Tạo bản ghi Master Buyer",
  "buyer_master.merged": "Hợp nhất bản ghi Master Buyer",
  "buyer_master.updated": "Cập nhật Golden Record Master Buyer",
  "buyer_master.verification_changed": "Đổi trạng thái xác minh Master Buyer",
  "buyer_master_change_request.approved": "Duyệt đề xuất sửa Master Buyer (cũ)",
  "buyer_master_change_request.cancelled": "Hủy đề xuất sửa Master Buyer (cũ)",
  "buyer_master_change_request.created": "Tạo đề xuất sửa Master Buyer (cũ)",
  "buyer_master_change_request.rejected": "Từ chối đề xuất sửa Master Buyer (cũ)",
  "buyer_source.created": "Thêm nguồn khách hàng",
  "buyer_source.updated": "Cập nhật nguồn khách hàng",
  "buyer_type.created": "Thêm loại khách hàng",
  "buyer_type.updated": "Cập nhật loại khách hàng",
  "country.updated": "Cập nhật danh mục quốc gia",
  "country.upserted": "Cập nhật danh mục quốc gia",
  "delegation.granted": "Cấp quyết định ủy quyền",
  "delegation.updated": "Điều chỉnh quyết định ủy quyền",
  "delegation.revoked": "Thu hồi quyết định ủy quyền",
  "kpi_targets.updated": "Cập nhật chỉ tiêu KPI lợi nhuận 3 tầng (USD)",
  "department.created": "Tạo phòng kinh doanh",
  "department.updated": "Cập nhật phòng kinh doanh",
  "export_policy.updated": "Cập nhật chính sách xuất dữ liệu",
  "market_region.created": "Thêm khu vực thị trường",
  "market_region.updated": "Cập nhật khu vực thị trường",
  "next_action.cancelled": "Hủy việc chăm sóc",
  "next_action.completed": "Hoàn thành việc chăm sóc",
  "next_action.created": "Tạo việc chăm sóc tiếp theo",
  "next_action.rescheduled": "Dời lịch việc chăm sóc",
  "outlook_email.ignored_personal": "Loại trừ thư cá nhân",
  "outlook_email.linked": "Liên kết thư Outlook vào khách hàng",
  "product_group.created": "Thêm nhóm sản phẩm",
  "product_group.updated": "Cập nhật nhóm sản phẩm",
  "report.exported": "Xuất báo cáo quản trị",
  "sales_group.created": "Tạo nhóm kinh doanh",
  "sales_group.updated": "Cập nhật nhóm kinh doanh",
  "system.seed_demo_data": "Khởi tạo dữ liệu mẫu",
  "system_setting.updated": "Cập nhật tham số hệ thống",
  "user.created": "Tạo tài khoản người dùng",
  "user.locked": "Khóa tài khoản người dùng",
  "user.offboarded": "Xử lý nhân sự nghỉ việc",
  "user.transferred_department": "Chuyển phòng nhân sự",
  // Module 2 — Opportunity & Shared M2 Catalogs
  "opportunity.created": "Tạo cơ hội kinh doanh",
  "opportunity.updated": "Cập nhật cơ hội kinh doanh",
  "opportunity.reassigned": "Phân công lại cơ hội kinh doanh",
  "opportunity.stage_changed": "Chuyển giai đoạn Pipeline",
  "opportunity.stage_request_created": "Gửi đề xuất chuyển giai đoạn / Won / Lost",
  "opportunity.stage_request_decided": "Phê duyệt đề xuất chuyển giai đoạn / Won / Lost",
  "opportunity.stage_request_approved": "Phê duyệt đề xuất chuyển giai đoạn / Won / Lost",
  "opportunity.stage_request_rejected": "Từ chối đề xuất chuyển giai đoạn / Won / Lost",
  "opportunity.line_item_added": "Thêm dòng sản phẩm cơ hội",
  "opportunity.line_item_updated": "Cập nhật dòng sản phẩm cơ hội",
  "opportunity.line_item_removed": "Gỡ mềm dòng sản phẩm cơ hội",
  "opportunity_line_item.added": "Thêm dòng sản phẩm cơ hội",
  "opportunity_line_item.updated": "Cập nhật dòng sản phẩm cơ hội",
  "opportunity_line_item.removed": "Gỡ mềm dòng sản phẩm cơ hội",
  "opportunity_competitor.added": "Thêm thông tin đối thủ cạnh tranh",
  "opportunity_negotiation.created": "Ghi nhận nội dung đàm phán",
  "opportunity.priority_proposed": "Đề xuất mức ưu tiên cơ hội",
  "opportunity.priority_decided": "Xác nhận mức ưu tiên cơ hội",
  "opportunity.priority_approved": "Duyệt mức ưu tiên cơ hội",
  "opportunity.priority_adjusted": "Điều chỉnh mức ưu tiên cơ hội",
  "opportunity.priority_rejected": "Từ chối đề xuất ưu tiên cơ hội",
  "opportunity.buyer_repointed_on_merge": "Đồng bộ cơ hội sau hợp nhất khách hàng",
  "opportunity.locked_by_buyer_stopped": "Khóa cơ hội do khách hàng ngừng khai thác",
  "opportunity.manager_handover": "Bàn giao cơ hội khi chuyển quản lý",
  "opportunity.employee_offboarded": "Chuyển cơ hội chờ phân công lại (nhân sự nghỉ việc)",
  "opportunity.employee_transferred": "Chuyển cơ hội chờ phân công lại (nhân sự chuyển phòng)",
  "opportunity.exported_excel": "Xuất Excel danh sách cơ hội kinh doanh",
  "opportunity_profit_version.created": "Lưu phiên bản lợi nhuận dự kiến",
  "opportunity_profit_version.confirmed": "Xác nhận phiên bản lợi nhuận dự kiến",
  "opportunity_profit_version.adjustment_requested": "Yêu cầu điều chỉnh phiên bản lợi nhuận dự kiến",
  "opportunity_fx_rate.requested": "Đề xuất tỷ giá riêng cho cơ hội",
  "opportunity_fx_rate.decided": "Phê duyệt đề xuất tỷ giá riêng",
  "opportunity_fx_rate.approved": "Phê duyệt tỷ giá riêng cơ hội",
  "opportunity_fx_rate.rejected": "Từ chối đề xuất tỷ giá riêng cơ hội",
  "opportunity_export_cost.added": "Thêm chi phí xuất khẩu dự kiến",
  "opportunity_export_cost.updated": "Cập nhật chi phí xuất khẩu dự kiến",
  "opportunity_export_cost.removed": "Gỡ chi phí xuất khẩu dự kiến",
  "opportunity_export_cost.allocated": "Phân bổ chi phí xuất khẩu theo sản phẩm",
  "opportunity_cost_allocation.updated": "Phân bổ chi phí xuất khẩu theo sản phẩm",
  "quotation.created": "Tạo phiên bản báo giá nháp",
  "quotation.updated": "Cập nhật bản nháp báo giá",
  "quotation.submitted": "Trình phê duyệt báo giá",
  "quotation.decided": "Xử lý phê duyệt báo giá",
  "quotation.marked_sent": "Ghi nhận đã gửi báo giá cho khách hàng",
  "opportunity_quotation.created": "Tạo phiên bản báo giá nháp",
  "opportunity_quotation.submitted": "Trình phê duyệt báo giá",
  "opportunity_quotation.approved": "Phê duyệt báo giá",
  "opportunity_quotation.forwarded_to_group": "Chuyển báo giá lên Trưởng nhóm xem xét",
  "opportunity_quotation.endorsed_to_director": "Trưởng nhóm xác nhận trình báo giá lên Giám đốc",
  "opportunity_quotation.revision_requested": "Yêu cầu chỉnh sửa báo giá",
  "opportunity_quotation.rejected": "Từ chối báo giá",
  "opportunity_quotation.sent": "Ghi nhận đã gửi báo giá cho khách hàng",
  "opportunity_activity.created": "Ghi nhận tương tác cơ hội",
  "opportunity_activity.linked": "Liên kết tương tác / thư Outlook vào cơ hội",
  "buyer_activity.updated": "Chỉnh sửa nội dung tương tác",
  "buyer_activity.adjustment_requested": "Yêu cầu bổ sung nội dung tương tác",
  "opportunity_next_action.created": "Tạo Next Action cơ hội",
  "opportunity_next_action.completed": "Hoàn thành Next Action cơ hội",
  "opportunity_next_action.rescheduled": "Dời lịch Next Action cơ hội",
  "opportunity_order.linked": "Liên kết đơn hàng vào cơ hội",
  "opportunity_order.profit_allocated": "Phân bổ lợi nhuận thực đơn hàng",
  "opportunity_order_link.created": "Liên kết đơn hàng vào cơ hội",
  "opportunity_order_profit.allocated": "Phân bổ lợi nhuận thực đơn hàng",
  "opportunity_alert.status_updated": "Cập nhật trạng thái cảnh báo cơ hội",
  "department_alert_threshold.updated": "Cập nhật ngưỡng cảnh báo cấp phòng",
  "opportunity_data.exported": "Xuất Excel danh sách cơ hội kinh doanh",
  "opportunity_report.exported": "Xuất báo cáo quản trị cơ hội",
  "opportunity_report.exported_xlsx": "Xuất báo cáo cơ hội (Excel)",
  "opportunity_report.exported_pdf": "Xuất báo cáo cơ hội (PDF)",
  "export_order.created": "Tạo đơn hàng xuất khẩu",
  "export_order.updated": "Cập nhật đơn hàng xuất khẩu",
  "export_order.profit_submitted": "Trình xác nhận lợi nhuận thực đơn hàng",
  "export_order.profit_confirmed": "Xác nhận & khóa lợi nhuận thực đơn hàng",
  "export_order.profit_adjustment_requested": "Đề xuất điều chỉnh lợi nhuận thực đơn hàng",
  "export_order.profit_adjustment_decided": "Phê duyệt điều chỉnh lợi nhuận thực đơn hàng",
  "export_order.profit_adjustment_approved": "Phê duyệt điều chỉnh lợi nhuận thực đơn hàng",
  "export_order.profit_adjustment_rejected": "Từ chối điều chỉnh lợi nhuận thực đơn hàng",
  "export_order.post_won_event_recorded": "Ghi nhận sự kiện hậu Won đơn hàng",
  "product.created": "Thêm sản phẩm cụ thể",
  "product.updated": "Cập nhật sản phẩm cụ thể",
  "export_cost_category.created": "Thêm hạng mục chi phí xuất khẩu",
  "export_cost_category.updated": "Cập nhật hạng mục chi phí xuất khẩu",
  "exchange_rate.created": "Ban hành tỷ giá hệ thống mới",
  "company_bank_account.created": "Thêm tài khoản ngân hàng nhận Deposit",
  "company_bank_account.updated": "Cập nhật tài khoản ngân hàng nhận Deposit",
  "attachment.uploaded": "Tải lên tệp đính kèm",
};

export function AdminCatalogsPage({ section = "org" }: { section?: AdminTab }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const tab = section;

  const accessLevelLabel = (lvl: string) => {
    if (lvl === "read_only") return "Chỉ xem";
    if (lvl === "read_and_export") return "Xem và xuất tệp";
    if (lvl === "full_director_authority")
      return "Toàn quyền tương đương Giám đốc";
    return lvl;
  };

  const grantStatusLabel = (st: string) => {
    if (st === "active") return "Đang hiệu lực";
    if (st === "revoked") return "Đã thu hồi";
    if (st === "expired") return "Hết hạn";
    return st;
  };

  const scopeTypeLabel = (sc: string) => {
    if (sc === "company") return "Toàn công ty";
    if (sc === "group" || sc === "groups") return "Theo nhóm";
    if (sc === "department" || sc === "departments") return "Theo phòng";
    return sc;
  };
  const pageSize = useDefaultPageSize();
  const { notify: setBanner } = useToast();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  // Org CRUD inputs
  const [newGroupCode, setNewGroupCode] = useState("");
  const [newGroupName, setNewGroupName] = useState("");
  const [editGroupId, setEditGroupId] = useState<string | null>(null);
  const [editGroupName, setEditGroupName] = useState("");

  const [newDeptGroupId, setNewDeptGroupId] = useState("");
  const [newDeptCode, setNewDeptCode] = useState("");
  const [newDeptName, setNewDeptName] = useState("");
  const [editDeptId, setEditDeptId] = useState<string | null>(null);
  const [editDeptName, setEditDeptName] = useState("");
  const [editDeptGroupId, setEditDeptGroupId] = useState("");
  const [deptListPage, setDeptListPage] = useState(1);
  const [auditPage, setAuditPage] = useState(1);

  // System Setting inline edit
  const [editSettingKey, setEditSettingKey] = useState<string | null>(null);
  const [editSettingVal, setEditSettingVal] = useState("");
  const [editSettingReason, setEditSettingReason] = useState("");

  // Delegation Grant form
  const [granteeId, setGranteeId] = useState("");
  const [accessLevel, setAccessLevel] = useState<DelegationAccessLevel>("read_only");
  const [grantScopeType, setGrantScopeType] = useState<"company" | "groups" | "departments">("company");
  const [grantScopeIds, setGrantScopeIds] = useState<string[]>([]);
  const [grantReportTypes, setGrantReportTypes] = useState<string[]>(["ALL"]);
  const [purpose, setPurpose] = useState("");
  const [hoursValid, setHoursValid] = useState("24");

  const canManageDelegations = Boolean(
    user && (user.role === "director" || user.has_director_authority)
  );
  const canManageExportPolicies = Boolean(
    user && (user.role === "director" || user.has_director_authority)
  );
  const isItAdmin = user?.role === "it_admin";
  const DIRECTOR_ONLY_SETTING_KEYS = new Set([
    "kpi.profit_targets_usd",
    "quotation.dept_mgr_min_margin_pct",
    "quotation.dept_mgr_max_value_usd",
    "fx.dept_mgr_max_deviation_pct",
  ]);

  const needsOrgData = tab === "org" || tab === "users" || tab === "delegations";
  const groupsQuery = useQuery({
    queryKey: ["catalogs", "groups"],
    queryFn: () => apiFetch<SalesGroup[]>("/catalogs/groups"),
    enabled: needsOrgData,
  });
  const deptsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: needsOrgData,
  });
  const settingsQuery = useQuery({
    queryKey: ["admin", "settings"],
    queryFn: () => apiFetch<SystemSetting[]>("/admin/settings"),
    enabled: tab === "policies",
  });
  const exportPoliciesQuery = useQuery({
    queryKey: ["admin", "export-policies"],
    queryFn: () => apiFetch<RoleExportPolicy[]>("/admin/export-policies"),
    enabled: tab === "policies" && canManageExportPolicies,
  });
  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => apiFetch<UserRow[]>("/users"),
    enabled: tab === "delegations",
  });
  const grantsQuery = useQuery({
    queryKey: ["admin", "delegation-grants"],
    queryFn: () => apiFetch<DelegationGrantRow[]>("/delegation-grants"),
    enabled: tab === "delegations",
  });
  const auditQuery = useQuery({
    queryKey: ["admin", "audit-logs", auditPage, pageSize],
    queryFn: () =>
      apiFetch<PaginatedResponse<AuditLogRow>>(
        `/audit-logs?page=${auditPage}&page_size=${pageSize}`
      ),
    enabled: tab === "audit",
  });

  const createGroupMutation = useMutation({
    mutationFn: () =>
      apiFetch("/admin/groups", {
        method: "POST",
        body: JSON.stringify({ code: newGroupCode, name: newGroupName }),
      }),
    onSuccess: () => {
      setNewGroupCode("");
      setNewGroupName("");
      setBanner({ type: "ok", text: "Đã tạo Nhóm kinh doanh mới." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (err) =>
      setBanner({ type: "err", text: err instanceof ApiClientError ? err.message : "Lỗi tạo nhóm." }),
  });

  const updateGroupMutation = useMutation({
    mutationFn: (payload: { id: string; name?: string; is_active?: boolean }) =>
      apiFetch(`/admin/groups/${payload.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: payload.name, is_active: payload.is_active }),
      }),
    onSuccess: () => {
      setEditGroupId(null);
      setBanner({ type: "ok", text: "Đã cập nhật Nhóm kinh doanh." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (err) =>
      setBanner({ type: "err", text: err instanceof ApiClientError ? err.message : "Lỗi cập nhật nhóm." }),
  });

  const createDeptMutation = useMutation({
    mutationFn: () =>
      apiFetch("/admin/departments", {
        method: "POST",
        body: JSON.stringify({
          group_id: newDeptGroupId || groupsQuery.data?.[0]?.id,
          code: newDeptCode,
          name: newDeptName,
        }),
      }),
    onSuccess: () => {
      setNewDeptCode("");
      setNewDeptName("");
      setBanner({ type: "ok", text: "Đã tạo Phòng kinh doanh mới." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (err) =>
      setBanner({ type: "err", text: err instanceof ApiClientError ? err.message : "Lỗi tạo phòng." }),
  });

  const updateDeptMutation = useMutation({
    mutationFn: (payload: { id: string; name?: string; group_id?: string; is_active?: boolean }) =>
      apiFetch(`/admin/departments/${payload.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: payload.name,
          group_id: payload.group_id,
          is_active: payload.is_active,
        }),
      }),
    onSuccess: () => {
      setEditDeptId(null);
      setBanner({ type: "ok", text: "Đã cập nhật Phòng kinh doanh." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (err) =>
      setBanner({ type: "err", text: err instanceof ApiClientError ? err.message : "Lỗi cập nhật phòng." }),
  });

  const updateSettingMutation = useMutation({
    mutationFn: (s: SystemSetting) => {
      const prevVal = s.value_json.value;
      const parsedVal =
        typeof prevVal === "number" && !Number.isNaN(Number(editSettingVal))
          ? Number(editSettingVal)
          : editSettingVal;
      return apiFetch(`/admin/settings/${encodeURIComponent(s.key)}`, {
        method: "PUT",
        body: JSON.stringify({
          value_json: { ...s.value_json, value: parsedVal },
          reason: editSettingReason.trim() || "Cập nhật cấu hình tham số hệ thống",
        }),
      });
    },
    onSuccess: () => {
      setEditSettingKey(null);
      setEditSettingReason("");
      setBanner({
        type: "ok",
        text: "Đã lưu tham số cấu hình và ghi nhật ký hệ thống.",
      });
      void queryClient.invalidateQueries({ queryKey: ["admin", "settings"] });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "ui-config"] });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit-logs"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Lỗi cập nhật tham số.",
      }),
  });

  const createGrantMutation = useMutation({
    mutationFn: () => {
      const now = new Date();
      const exp = new Date(now.getTime() + Math.max(1, Number(hoursValid)) * 3600 * 1000);
      return apiFetch("/delegation-grants", {
        method: "POST",
        body: JSON.stringify({
          grantee_user_id: granteeId,
          access_level: accessLevel,
          scope_type: grantScopeType,
          scope_ids: grantScopeType === "company" ? [] : grantScopeIds,
          allowed_report_types: grantReportTypes.length > 0 ? grantReportTypes : ["ALL"],
          purpose,
          starts_at: now.toISOString(),
          expires_at: exp.toISOString(),
        }),
      });
    },
    onSuccess: () => {
      setPurpose("");
      setGrantScopeIds([]);
      setBanner({ type: "ok", text: "Đã cấp quyền ủy quyền có thời hạn và ghi nhật ký." });
      void queryClient.invalidateQueries({ queryKey: ["admin", "delegation-grants"] });
    },
    onError: (err) =>
      setBanner({ type: "err", text: err instanceof ApiClientError ? err.message : "Cấp quyền thất bại." }),
  });

  const revokeGrantMutation = useMutation({
    mutationFn: ({ grantId, reason }: { grantId: string; reason: string }) =>
      apiFetch(`/delegation-grants/${grantId}/revoke`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã thu hồi quyền ủy quyền." });
      void queryClient.invalidateQueries({ queryKey: ["admin", "delegation-grants"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Thu hồi quyền ủy quyền thất bại.",
      }),
  });

  const togglePolicyMutation = useMutation({
    mutationFn: ({
      policy,
      field,
    }: {
      policy: RoleExportPolicy;
      field: "can_export_buyer_excel" | "can_export_opportunity_excel" | "can_export_reports";
    }) =>
      apiFetch(`/admin/export-policies/${policy.role}`, {
        method: "PUT",
        body: JSON.stringify({
          can_export_buyer_excel:
            field === "can_export_buyer_excel"
              ? !policy.can_export_buyer_excel
              : policy.can_export_buyer_excel,
          can_export_opportunity_excel:
            field === "can_export_opportunity_excel"
              ? !policy.can_export_opportunity_excel
              : policy.can_export_opportunity_excel,
          can_export_reports:
            field === "can_export_reports"
              ? !policy.can_export_reports
              : policy.can_export_reports,
          reason:
            field === "can_export_buyer_excel"
              ? "Cập nhật chính sách xuất danh sách khách hàng"
              : field === "can_export_opportunity_excel"
                ? "Cập nhật chính sách xuất danh sách cơ hội kinh doanh"
                : "Cập nhật chính sách xuất báo cáo Excel/PDF",
        }),
      }),
    onSuccess: () => {
      setBanner({
        type: "ok",
        text: "Đã cập nhật chính sách xuất dữ liệu.",
      });
      void queryClient.invalidateQueries({ queryKey: ["admin", "export-policies"] });
    },
  });

  const groups = groupsQuery.data ?? [];
  const depts = deptsQuery.data ?? [];
  const groupNameById = new Map(groups.map((g) => [g.id, g.name]));

  function handleGroupSubmit(e: FormEvent) {
    e.preventDefault();
    setConfirmCfg({
      title: "Xác nhận thêm Nhóm kinh doanh mới",
      confirmLabel: "Thêm Nhóm",
      details: [
        { label: "Mã nhóm", value: newGroupCode.trim().toUpperCase() },
        { label: "Tên nhóm", value: newGroupName.trim() },
      ],
      onConfirm: () => createGroupMutation.mutateAsync(),
    });
  }
  function handleDeptSubmit(e: FormEvent) {
    e.preventDefault();
    const targetGroupId = newDeptGroupId || groups[0]?.id || "";
    setConfirmCfg({
      title: "Xác nhận thêm Phòng kinh doanh mới",
      confirmLabel: "Thêm Phòng",
      details: [
        { label: "Thuộc nhóm", value: groupNameById.get(targetGroupId) ?? "—" },
        { label: "Mã phòng", value: newDeptCode.trim().toUpperCase() },
        { label: "Tên phòng", value: newDeptName.trim() },
      ],
      onConfirm: () => createDeptMutation.mutateAsync(),
    });
  }
  function handleGrantSubmit(e: FormEvent) {
    e.preventDefault();
    const targetUser = (usersQuery.data ?? []).find((u) => u.id === granteeId);
    setConfirmCfg({
      title: "Xác nhận cấp quyền ủy quyền có thời hạn",
      description: "Mọi thao tác trong thời gian ủy quyền sẽ được lưu vết mã ủy quyền vào nhật ký hệ thống.",
      variant: accessLevel === "full_director_authority" ? "warning" : "primary",
      confirmLabel: "Cấp ủy quyền",
      details: [
        {
          label: "Người nhận",
          value: targetUser ? `${targetUser.full_name} (${targetUser.email})` : granteeId,
        },
        { label: "Mức quyền", value: accessLevelLabel(accessLevel) },
        {
          label: "Phạm vi dữ liệu",
          value:
            grantScopeType === "company"
              ? "Toàn công ty"
              : `${scopeTypeLabel(grantScopeType)} (${grantScopeIds.length} mục đã chọn)`,
        },
        {
          label: "Nhóm báo cáo",
          value: grantReportTypes.includes("ALL")
            ? "Tất cả (6 nhóm)"
            : grantReportTypes.join(", "),
        },
        { label: "Thời hạn hiệu lực", value: `${hoursValid} ${"giờ"}` },
        { label: "Mục đích", value: purpose.trim() },
      ],
      onConfirm: () => createGrantMutation.mutateAsync(),
    });
  }

  const sectionMeta = ADMIN_SECTION_META[tab];

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-baseline gap-2">
        <h1 className="text-lg font-bold text-slate-900">{sectionMeta.title}</h1>
        <span className="text-xs text-slate-500">{sectionMeta.subtitle}</span>
      </div>

      {/* TAB 1: Nhóm & Phòng (Full CRUD) */}
      {tab === "org" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Quản trị Nhóm kinh doanh</h2>
            <form onSubmit={handleGroupSubmit} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                name="admin_catalogs_page_new_group_code_1"
                required
                value={newGroupCode}
                onChange={(e) => setNewGroupCode(e.target.value)}
                placeholder="Mã (GROUP_C)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                name="admin_catalogs_page_new_group_name_2"
                required
                value={newGroupName}
                onChange={(e) => setNewGroupName(e.target.value)}
                placeholder="Tên nhóm"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 text-white px-2.5 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                Thêm Nhóm
              </button>
            </form>

            <div className="rounded-lg border border-slate-200 overflow-hidden">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-2.5 py-1.5">Mã</th>
                    <th className="px-2.5 py-1.5">Tên nhóm</th>
                    <th className="px-2.5 py-1.5 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {groups.map((g) => (
                    <tr key={g.id} className="hover:bg-slate-50">
                      <td className="px-2.5 py-1.5 font-mono font-semibold text-slate-700">
                        {g.code}
                      </td>
                      <td className="px-2.5 py-1.5">
                        {editGroupId === g.id ? (
                          <input
                            name="admin_catalogs_page_edit_group_name_3"
                            value={editGroupName}
                            onChange={(e) => setEditGroupName(e.target.value)}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs w-36"
                          />
                        ) : (
                          <span className="font-medium text-slate-900">{g.name}</span>
                        )}
                      </td>
                      <td className="px-2.5 py-1.5 text-right space-x-2 whitespace-nowrap">
                        {editGroupId === g.id ? (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmCfg({
                                  title: "Xác nhận sửa tên Nhóm kinh doanh",
                                  confirmLabel: "Lưu thay đổi",
                                  details: [
                                    { label: "Mã nhóm", value: g.code },
                                    { label: "Tên cũ", value: g.name },
                                    { label: "Tên mới", value: editGroupName.trim() },
                                  ],
                                  onConfirm: () =>
                                    updateGroupMutation.mutateAsync({ id: g.id, name: editGroupName }),
                                })
                              }
                              className="text-emerald-700 font-semibold"
                            >
                              Lưu
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditGroupId(null)}
                              className="text-slate-500"
                            >
                              Hủy
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setEditGroupId(g.id);
                                setEditGroupName(g.name);
                              }}
                              className="text-brand-600 hover:underline"
                            >
                              Sửa
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmCfg({
                                  title: g.is_active
                                    ? "Xác nhận ngừng hoạt động Nhóm"
                                    : "Xác nhận kích hoạt lại Nhóm",
                                  variant: g.is_active ? "warning" : "primary",
                                  confirmLabel: g.is_active ? "Tạm ngưng" : "Kích hoạt",
                                  details: [
                                    { label: "Mã nhóm", value: g.code },
                                    { label: "Tên nhóm", value: g.name },
                                    {
                                      label: "Trạng thái mới",
                                      value: g.is_active ? "Tạm ngưng" : "Đang hoạt động",
                                    },
                                  ],
                                  onConfirm: () =>
                                    updateGroupMutation.mutateAsync({
                                      id: g.id,
                                      is_active: !g.is_active,
                                    }),
                                })
                              }
                              className={g.is_active ? "text-slate-600" : "text-emerald-700"}
                            >
                              {g.is_active ? "Tắt" : "Bật"}
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Quản trị Phòng kinh doanh</h2>
            <form onSubmit={handleDeptSubmit} className="grid grid-cols-1 sm:grid-cols-4 gap-2">
              <select
                name="admin_catalogs_page_new_dept_group_id_4"
                value={newDeptGroupId || groups[0]?.id || ""}
                onChange={(e) => setNewDeptGroupId(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
              <input
                name="admin_catalogs_page_new_dept_code_5"
                required
                value={newDeptCode}
                onChange={(e) => setNewDeptCode(e.target.value)}
                placeholder="Mã phòng (A8)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                name="admin_catalogs_page_new_dept_name_6"
                required
                value={newDeptName}
                onChange={(e) => setNewDeptName(e.target.value)}
                placeholder="Tên phòng"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 text-white px-2.5 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                Thêm Phòng
              </button>
            </form>

            <div className="rounded-lg border border-slate-200 overflow-hidden">
              <TableScrollArea maxHeightClassName="max-h-[calc(100vh-310px)]">
                <table className="w-full text-xs text-left">
                  <thead className="sticky top-0 z-10 crm-thead">
                    <tr>
                      <th className="px-2.5 py-1.5">Mã</th>
                      <th className="px-2.5 py-1.5">Tên phòng</th>
                      <th className="px-2.5 py-1.5">Nhóm</th>
                      <th className="px-2.5 py-1.5">Trạng thái</th>
                      <th className="px-2.5 py-1.5 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {depts
                      .slice(
                        (Math.min(
                          deptListPage,
                          Math.max(1, Math.ceil(depts.length / pageSize))
                        ) -
                          1) *
                          pageSize,
                        Math.min(
                          deptListPage,
                          Math.max(1, Math.ceil(depts.length / pageSize))
                        ) * pageSize
                      )
                      .map((d) => (
                        <tr key={d.id} className="hover:bg-slate-50">
                          <td className="px-2.5 py-1.5 font-mono font-semibold text-slate-800 whitespace-nowrap">
                            {d.code}
                          </td>
                          <td className="px-2.5 py-1.5">
                            {editDeptId === d.id ? (
                              <input
                                name="admin_catalogs_page_edit_dept_name_7"
                                value={editDeptName}
                                onChange={(e) => setEditDeptName(e.target.value)}
                                className="rounded border border-slate-300 px-2 py-0.5 text-xs w-40"
                              />
                            ) : (
                              <span className="text-slate-800">{d.name}</span>
                            )}
                          </td>
                          <td className="px-2.5 py-1.5 whitespace-nowrap">
                            {editDeptId === d.id ? (
                              <select
                                name="admin_catalogs_page_edit_dept_group_id_8"
                                value={editDeptGroupId}
                                onChange={(e) => setEditDeptGroupId(e.target.value)}
                                className="rounded border border-slate-300 px-1.5 py-0.5 text-xs bg-white"
                              >
                                {groups.map((g) => (
                                  <option key={g.id} value={g.id}>
                                    {g.name}
                                  </option>
                                ))}
                              </select>
                            ) : (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">
                                {groupNameById.get(d.group_id) ?? "—"}
                              </span>
                            )}
                          </td>
                          <td className="px-2.5 py-1.5 whitespace-nowrap">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                                d.is_active
                                  ? "bg-emerald-50 text-emerald-700"
                                  : "bg-slate-100 text-slate-500"
                              }`}
                            >
                              {d.is_active ? "Hoạt động" : "Tắt"}
                            </span>
                          </td>
                          <td className="px-2.5 py-1.5 text-right whitespace-nowrap space-x-2">
                            {editDeptId === d.id ? (
                              <>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setConfirmCfg({
                                      title: "Xác nhận cập nhật Phòng kinh doanh",
                                      confirmLabel: "Lưu thay đổi",
                                      details: [
                                        { label: "Mã phòng", value: d.code },
                                        { label: "Tên phòng mới", value: editDeptName.trim() },
                                        {
                                          label: "Nhóm mới",
                                          value: groupNameById.get(editDeptGroupId) ?? "—",
                                        },
                                      ],
                                      onConfirm: () =>
                                        updateDeptMutation.mutateAsync({
                                          id: d.id,
                                          name: editDeptName,
                                          group_id: editDeptGroupId,
                                        }),
                                    })
                                  }
                                  className="text-emerald-700 font-semibold"
                                >
                                  <Check className="h-3.5 w-3.5 inline" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setEditDeptId(null)}
                                  className="text-slate-500"
                                >
                                  <X className="h-3.5 w-3.5 inline" />
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditDeptId(d.id);
                                    setEditDeptName(d.name);
                                    setEditDeptGroupId(d.group_id);
                                  }}
                                  className="text-brand-600 hover:underline inline-flex items-center gap-0.5"
                                >
                                  <Edit3 className="h-3 w-3" />
                                  Sửa
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setConfirmCfg({
                                      title: d.is_active
                                        ? "Xác nhận tạm ngưng Phòng"
                                        : "Xác nhận kích hoạt lại Phòng",
                                      variant: d.is_active ? "warning" : "primary",
                                      confirmLabel: d.is_active ? "Tạm ngưng" : "Kích hoạt",
                                      details: [
                                        { label: "Phòng", value: `${d.code} — ${d.name}` },
                                        {
                                          label: "Trạng thái mới",
                                          value: d.is_active ? "Tạm ngưng" : "Hoạt động",
                                        },
                                      ],
                                      onConfirm: () =>
                                        updateDeptMutation.mutateAsync({
                                          id: d.id,
                                          is_active: !d.is_active,
                                        }),
                                    })
                                  }
                                  className="text-slate-600 inline-flex items-center gap-0.5"
                                >
                                  <Power className="h-3 w-3" />
                                  {d.is_active ? "Tắt" : "Bật"}
                                </button>
                              </>
                            )}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </TableScrollArea>
            </div>

            <PaginationBar
              page={deptListPage}
              totalPages={Math.max(1, Math.ceil(depts.length / pageSize))}
              totalItems={depts.length}
              pageSize={pageSize}
              itemLabel="phòng"
              onPageChange={setDeptListPage}
            />
          </div>
        </div>
      )}

      {/* TAB 2: Countries & Market Regions CRUD */}
      {tab === "geo" && <GeoCatalogsManager onNotify={setBanner} />}

      {/* TAB 3: Buyer Source, Buyer Type, Product Interest CRUD */}
      {tab === "buyer_masters" && <BuyerMasterCatalogsManager onNotify={setBanner} />}

      {/* TAB 3B: Module 2 Master Catalogs (Products, Export Costs, FX Rates, Bank Accounts) */}
      {tab === "opp_masters" && <OpportunityMasterCatalogsManager onNotify={setBanner} />}

      {/* TAB 4: Users & HR Lifecycle */}
      {tab === "users" && <UsersHrManager groups={groups} departments={depts} onNotify={setBanner} />}

      {/* TAB 5: System Settings (Editable) & Export Policies */}
      {tab === "policies" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {canManageExportPolicies && (
          <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Chính sách xuất dữ liệu theo vai trò (Giám đốc duyệt)
            </h2>
            <div className="rounded-lg border border-slate-200 overflow-hidden">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 py-2">Vai trò</th>
                    <th className="px-3 py-2 text-right">Xuất DS khách</th>
                    <th className="px-3 py-2 text-right">Xuất DS Cơ hội</th>
                    <th className="px-3 py-2 text-right">Xuất báo cáo</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(exportPoliciesQuery.data ?? []).map((p) => (
                    <tr key={p.role} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-medium text-slate-800">
                        {ROLE_LABELS[p.role as UserRole] ?? p.role}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          disabled={!canManageExportPolicies}
                          onClick={() =>
                            setConfirmCfg({
                              title: "Xác nhận thay đổi chính sách xuất danh sách khách hàng",
                              variant: "warning",
                              confirmLabel: p.can_export_buyer_excel
                                ? "Tắt quyền xuất"
                                : "Bật quyền xuất",
                              details: [
                                { label: "Vai trò", value: ROLE_LABELS[p.role as UserRole] ?? p.role },
                                {
                                  label: "Quyền xuất danh sách khách hàng",
                                  value: `${
                                    p.can_export_buyer_excel ? "Đang bật" : "Đang tắt"
                                  } → ${!p.can_export_buyer_excel ? "Bật" : "Tắt"}`,
                                },
                              ],
                              onConfirm: () =>
                                togglePolicyMutation.mutateAsync({
                                  policy: p,
                                  field: "can_export_buyer_excel",
                                }),
                            })
                          }
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium disabled:opacity-60 ${
                            p.can_export_buyer_excel
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-white border border-slate-200 text-slate-600"
                          }`}
                        >
                          {p.can_export_buyer_excel ? "Đang bật" : "Đang tắt"}
                        </button>
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          disabled={!canManageExportPolicies}
                          onClick={() =>
                            setConfirmCfg({
                              title: "Xác nhận thay đổi chính sách xuất danh sách cơ hội kinh doanh",
                              variant: "warning",
                              confirmLabel: p.can_export_opportunity_excel
                                ? "Tắt quyền xuất"
                                : "Bật quyền xuất",
                              details: [
                                { label: "Vai trò", value: ROLE_LABELS[p.role as UserRole] ?? p.role },
                                {
                                  label: "Quyền xuất danh sách Cơ hội",
                                  value: `${
                                    p.can_export_opportunity_excel ? "Đang bật" : "Đang tắt"
                                  } → ${!p.can_export_opportunity_excel ? "Bật" : "Tắt"}`,
                                },
                              ],
                              onConfirm: () =>
                                togglePolicyMutation.mutateAsync({
                                  policy: p,
                                  field: "can_export_opportunity_excel",
                                }),
                            })
                          }
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium disabled:opacity-60 ${
                            p.can_export_opportunity_excel
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-white border border-slate-200 text-slate-600"
                          }`}
                        >
                          {p.can_export_opportunity_excel ? "Đang bật" : "Đang tắt"}
                        </button>
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          disabled={!canManageExportPolicies}
                          onClick={() =>
                            setConfirmCfg({
                              title: "Xác nhận thay đổi chính sách xuất báo cáo",
                              variant: "warning",
                              confirmLabel: p.can_export_reports
                                ? "Tắt quyền xuất"
                                : "Bật quyền xuất",
                              details: [
                                { label: "Vai trò", value: ROLE_LABELS[p.role as UserRole] ?? p.role },
                                {
                                  label: "Quyền xuất báo cáo Excel/PDF",
                                  value: `${
                                    p.can_export_reports ? "Đang bật" : "Đang tắt"
                                  } → ${!p.can_export_reports ? "Bật" : "Tắt"}`,
                                },
                              ],
                              onConfirm: () =>
                                togglePolicyMutation.mutateAsync({
                                  policy: p,
                                  field: "can_export_reports",
                                }),
                            })
                          }
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium disabled:opacity-60 ${
                            p.can_export_reports
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-white border border-slate-200 text-slate-600"
                          }`}
                        >
                          {p.can_export_reports ? "Đang bật" : "Đang tắt"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          )}

          <div
            className={`${
              canManageExportPolicies ? "lg:col-span-7" : "lg:col-span-12"
            } bg-white rounded-xl border border-slate-200 p-4 space-y-3`}
          >
            <h2 className="text-sm font-semibold text-slate-900">
              {isItAdmin
                ? "Tham số kỹ thuật hệ thống (chỉnh sửa động)"
                : "Tham số cấu hình ngưỡng hệ thống (chỉnh sửa động)"}
            </h2>
            <div className="rounded-lg border border-slate-200 overflow-hidden">
              <TableScrollArea maxHeightClassName="max-h-[calc(100vh-250px)]">
                <table className="w-full text-xs text-left">
                  <thead className="sticky top-0 z-10 crm-thead">
                    <tr>
                      <th className="px-3 py-2">Mã tham số & Mô tả</th>
                      <th className="px-3 py-2 whitespace-nowrap">Giá trị</th>
                      <th className="px-3 py-2 whitespace-nowrap text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(settingsQuery.data ?? [])
                      .filter(
                        (s) =>
                          s.key !== "kpi.profit_targets_usd" &&
                          (!isItAdmin || !DIRECTOR_ONLY_SETTING_KEYS.has(s.key))
                      )
                      .map((s) => (
                      <tr key={s.key} className="hover:bg-slate-50">
                        <td className="px-3 py-2">
                          <p className="font-mono font-semibold text-slate-800">{s.key}</p>
                          <p className="text-slate-500 text-[11px]">{s.description}</p>
                          {editSettingKey === s.key && (
                            <input
                              name="admin_catalogs_page_edit_setting_reason_9"
                              value={editSettingReason}
                              onChange={(e) => setEditSettingReason(e.target.value)}
                              placeholder="Lý do điều chỉnh tham số (ghi vào nhật ký hệ thống)..."
                              className="mt-1.5 w-full rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          )}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          {editSettingKey === s.key ? (
                            <input
                              name="admin_catalogs_page_edit_setting_val_10"
                              value={editSettingVal}
                              onChange={(e) => setEditSettingVal(e.target.value)}
                              className="rounded border border-brand-400 px-2 py-1 text-xs font-mono w-20"
                            />
                          ) : (
                            <span className="font-mono rounded bg-slate-100 px-2 py-0.5 text-slate-800">
                              {String(s.value_json.value)}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-right space-x-2">
                          {editSettingKey === s.key ? (
                            <>
                              <button
                                type="button"
                                onClick={() =>
                                  setConfirmCfg({
                                    title: "Xác nhận cập nhật tham số hệ thống",
                                    description:
                                      "Thay đổi sẽ áp dụng ngay trên toàn hệ thống và lưu vào nhật ký hệ thống.",
                                    variant: "warning",
                                    confirmLabel: "Lưu tham số",
                                    details: [
                                      { label: "Mã tham số", value: s.key },
                                      { label: "Mô tả", value: s.description },
                                      {
                                        label: "Giá trị cũ",
                                        value: String(s.value_json.value ?? "—"),
                                      },
                                      { label: "Giá trị mới", value: editSettingVal.trim() },
                                      {
                                        label: "Lý do",
                                        value:
                                          editSettingReason.trim() ||
                                          "Cập nhật cấu hình tham số hệ thống",
                                      },
                                    ],
                                    onConfirm: () => updateSettingMutation.mutateAsync(s),
                                  })
                                }
                                className="rounded bg-brand-600 text-white px-2 py-1 text-[11px] font-medium"
                              >
                                Lưu
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditSettingKey(null)}
                                className="text-slate-500 text-[11px]"
                              >
                                Hủy
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setEditSettingKey(s.key);
                                setEditSettingVal(String(s.value_json.value ?? ""));
                                setEditSettingReason("");
                              }}
                              className="text-brand-600 hover:underline font-medium"
                            >
                              Sửa
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableScrollArea>
            </div>
          </div>

          {canManageDelegations && (
            <div className="lg:col-span-12">
              <KpiTargetsManager onNotify={setBanner} />
            </div>
          )}
        </div>
      )}

      {/* TAB 5B: Department Alert Thresholds (Section 39) */}
      {tab === "dept_thresholds" && <DepartmentAlertThresholdsManager onNotify={setBanner} />}

      {/* TAB 6: Delegations */}
      {tab === "delegations" && (
        <div className="space-y-4">
          {canManageDelegations && (
            <form
              onSubmit={handleGrantSubmit}
              className="bg-white rounded-xl border border-slate-200 p-4 space-y-3"
            >
              <h2 className="text-sm font-semibold text-slate-900">
                {"Cấp quyền ủy quyền có thời hạn (Trợ lý Giám đốc)"}
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
                <select
                  name="admin_catalogs_page_grantee_id_11"
                  required
                  value={granteeId}
                  onChange={(e) => setGranteeId(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
                >
                  <option value="">
                    {"-- Chọn nhân sự nhận ủy quyền --"}
                  </option>
                  {(usersQuery.data ?? [])
                    .filter((u) => u.is_active)
                    .map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.full_name} ({ROLE_LABELS[u.role as UserRole] ?? u.role})
                      </option>
                    ))}
                </select>
                <select
                  name="admin_catalogs_page_access_level_12"
                  value={accessLevel}
                  onChange={(e) => setAccessLevel(e.target.value as DelegationAccessLevel)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
                >
                  <option value="read_only">{"Chỉ xem dữ liệu"}</option>
                  <option value="read_and_export">
                    {"Xem và xuất Excel / PDF"}
                  </option>
                  <option value="full_director_authority">
                    {"Toàn quyền tương đương Giám đốc"}
                  </option>
                </select>
                <select
                  name="admin_catalogs_page_grant_scope_type_13"
                  value={grantScopeType}
                  onChange={(e) => {
                    setGrantScopeType(e.target.value as "company" | "groups" | "departments");
                    setGrantScopeIds([]);
                  }}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
                >
                  <option value="company">Phạm vi: Toàn công ty</option>
                  <option value="groups">Phạm vi: Theo nhóm</option>
                  <option value="departments">Phạm vi: Theo phòng</option>
                </select>
                <input
                  name="admin_catalogs_page_hours_valid_14"
                  type="number"
                  min={1}
                  max={720}
                  value={hoursValid}
                  onChange={(e) => setHoursValid(e.target.value)}
                  placeholder={"Số giờ hiệu lực"}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  name="admin_catalogs_page_purpose_15"
                  required
                  minLength={5}
                  value={purpose}
                  onChange={(e) => setPurpose(e.target.value)}
                  placeholder={"Mục đích công việc *"}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>

              {grantScopeType !== "company" && (
                <div className="space-y-1.5">
                  <p className="text-[11px] font-medium text-slate-600">
                    {grantScopeType === "groups"
                      ? "Chọn các Nhóm kinh doanh được ủy quyền *:"
                      : "Chọn các Phòng kinh doanh được ủy quyền *:"}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {(grantScopeType === "groups"
                      ? groups.map((g) => ({ id: g.id, label: g.name }))
                      : depts.map((d) => ({ id: d.id, label: `Phòng ${d.code}` }))
                    ).map((opt) => {
                      const active = grantScopeIds.includes(opt.id);
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() =>
                            setGrantScopeIds((prev) =>
                              prev.includes(opt.id)
                                ? prev.filter((x) => x !== opt.id)
                                : [...prev, opt.id]
                            )
                          }
                          className={`rounded-full px-2.5 py-1 text-[11px] font-medium border ${
                            active
                              ? "bg-brand-600 text-white border-brand-600"
                              : "bg-slate-50 text-slate-700 border-slate-300"
                          }`}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <p className="text-[11px] font-medium text-slate-600">
                  Nhóm báo cáo được phép truy cập:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    { code: "ALL", label: "Tất cả (6 nhóm)" },
                    { code: "buyer_database", label: "Cơ sở dữ liệu" },
                    { code: "buyer_development", label: "Phát triển KH" },
                    { code: "buyer_ownership", label: "Sở hữu & Phân công" },
                    { code: "buyer_potential", label: "Tiềm năng A/B/C" },
                    { code: "customer_retention", label: "Giữ chân KH" },
                    { code: "buyer_performance", label: "Hiệu quả kinh doanh" },
                  ].map((rt) => {
                    const active = grantReportTypes.includes(rt.code);
                    return (
                      <button
                        key={rt.code}
                        type="button"
                        onClick={() => {
                          if (rt.code === "ALL") {
                            setGrantReportTypes(["ALL"]);
                          } else {
                            setGrantReportTypes((prev) => {
                              const withoutAll = prev.filter((x) => x !== "ALL");
                              const next = withoutAll.includes(rt.code)
                                ? withoutAll.filter((x) => x !== rt.code)
                                : [...withoutAll, rt.code];
                              return next.length === 0 ? ["ALL"] : next;
                            });
                          }
                        }}
                        className={`rounded-full px-2.5 py-1 text-[11px] font-medium border ${
                          active
                            ? "bg-slate-800 text-white border-slate-800"
                            : "bg-slate-50 text-slate-700 border-slate-300"
                        }`}
                      >
                        {rt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <button
                type="submit"
                disabled={grantScopeType !== "company" && grantScopeIds.length === 0}
                className="rounded-lg bg-brand-600 disabled:opacity-50 text-white px-4 py-2 text-xs font-medium"
              >
                {"Cấp quyền ủy quyền"}
              </button>
            </form>
          )}

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <TableScrollArea maxHeightClassName="max-h-[calc(100vh-310px)]">
              <table className="w-full text-xs text-left">
                <thead className="sticky top-0 z-10 crm-thead">
                  <tr>
                    <th className="px-3 py-2 whitespace-nowrap">Mức quyền</th>
                    <th className="px-3 py-2 whitespace-nowrap">Phạm vi</th>
                    <th className="px-3 py-2">Mục đích công việc</th>
                    <th className="px-3 py-2 whitespace-nowrap">Hết hạn</th>
                    <th className="px-3 py-2 whitespace-nowrap">Trạng thái</th>
                    <th className="px-3 py-2 whitespace-nowrap text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(grantsQuery.data ?? []).length === 0 ? (
                    <tr className="crm-empty-row">
                      <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                        Chưa có quyết định ủy quyền nào.
                      </td>
                    </tr>
                  ) : (
                    (grantsQuery.data ?? []).map((g) => (
                      <tr key={g.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-semibold text-slate-800 whitespace-nowrap">
                          {accessLevelLabel(g.access_level)}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                          {scopeTypeLabel(g.scope_type)}
                        </td>
                        <td className="px-3 py-2 text-slate-700 max-w-[260px] truncate" title={g.purpose}>
                          {g.purpose}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-500">
                          {new Date(g.expires_at).toLocaleString("vi-VN")}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              g.status === "active"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {grantStatusLabel(g.status)}
                          </span>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-right">
                          {canManageDelegations && g.status === "active" ? (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmCfg({
                                  title: "Xác nhận thu hồi quyền ủy quyền ngay lập tức",
                                  description:
                                    "Trợ lý Giám đốc sẽ lập tức mất toàn bộ quyền truy cập thuộc quyết định này.",
                                  variant: "danger",
                                  confirmLabel: "Thu hồi ngay",
                                  details: [
                                    { label: "Mức quyền", value: accessLevelLabel(g.access_level) },
                                    { label: "Mục đích", value: g.purpose },
                                    {
                                      label: "Hạn cũ",
                                      value: new Date(g.expires_at).toLocaleString("vi-VN"),
                                    },
                                  ],
                                  reasonInput: {
                                    label: "Lý do thu hồi quyền ủy quyền",
                                    placeholder: "Nhập lý do thu hồi cụ thể (tối thiểu 3 ký tự)...",
                                    required: true,
                                    minLength: 3,
                                  },
                                  onConfirm: (reason) =>
                                    revokeGrantMutation.mutateAsync({
                                      grantId: g.id,
                                      reason: reason || "Thu hồi quyền ủy quyền",
                                    }),
                                })
                              }
                              className="rounded bg-red-600 hover:bg-red-700 text-white px-2.5 py-1 text-[11px] font-medium"
                            >
                              Thu hồi ngay
                            </button>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </TableScrollArea>
          </div>
        </div>
      )}

      {/* TAB 7: Audit Log (dynamic records/page with sticky header & internal scroll) */}
      {tab === "audit" && (
        <div className="space-y-3">
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <TableScrollArea maxHeightClassName="max-h-[calc(100vh-200px)]">
            <table className="w-full text-xs text-left">
              <thead className="sticky top-0 z-10 crm-thead">
                <tr>
                  <th className="px-3 text-center whitespace-nowrap">Thời điểm</th>
                  <th className="px-3 text-left whitespace-nowrap">Phân hệ</th>
                  <th className="px-3 text-left">Vai trò</th>
                  <th className="px-3 text-left">Hành động</th>
                  <th className="px-3 text-center">Ủy quyền</th>
                  <th className="px-3 text-left">Lý do</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(auditQuery.data?.items ?? []).length === 0 ? (
                  <tr className="crm-empty-row">
                    <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                      Chưa có bản ghi nhật ký hệ thống nào.
                    </td>
                  </tr>
                ) : (
                  (auditQuery.data?.items ?? []).map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50">
                      <td className="px-3 py-1.5 text-center whitespace-nowrap text-slate-500 tabular-nums">
                        {new Date(log.occurred_at).toLocaleString("vi-VN")}
                      </td>
                      <td className="px-3 py-1.5 whitespace-nowrap">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            log.module_name === "shared-auth"
                              ? "bg-slate-100 text-slate-700"
                              : log.module_name === "shared-catalogs"
                                ? "bg-blue-50 text-blue-700"
                                : "bg-amber-50 text-amber-800"
                          }`}
                        >
                          {log.module_name === "shared-auth"
                            ? "Xác thực & Tài khoản"
                            : log.module_name === "shared-catalogs"
                              ? "Danh mục & Cấu hình"
                              : log.module_name === "shared-kpi"
                                ? "Chỉ tiêu KPI Lợi nhuận"
                                : log.module_name === "01-buyer"
                                  ? "Nghiệp vụ Khách hàng"
                                  : log.module_name === "02-opportunity"
                                    ? "Cơ hội kinh doanh"
                                    : log.module_name === "05-export-order"
                                      ? "Đơn hàng xuất khẩu"
                                      : log.module_name}
                        </span>
                      </td>
                      <td className="px-3 py-1.5 font-medium">
                        {ROLE_LABELS[log.actor_role as UserRole] ?? log.actor_role}
                      </td>
                      <td
                        className="px-3 py-1.5 text-slate-800 font-medium"
                        title={log.action}
                      >
                        {AUDIT_ACTION_LABELS[log.action] ?? log.action}
                      </td>
                      <td className="px-3 py-1.5 text-center font-medium text-amber-700">
                        {log.delegation_grant_id ? "Ủy quyền" : "—"}
                      </td>
                      <td className="px-3 py-1.5 text-slate-600 truncate max-w-[260px]" title={log.reason ?? ""}>
                        {log.reason ?? "—"}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </TableScrollArea>
          {auditQuery.data?.pagination && (
            <div className="px-4 pb-3">
              <PaginationBar
                page={auditQuery.data.pagination.page}
                totalPages={auditQuery.data.pagination.total_pages}
                totalItems={auditQuery.data.pagination.total_items}
                pageSize={pageSize}
                itemLabel={"nhật ký"}
                onPageChange={setAuditPage}
              />
            </div>
          )}
          </div>
        </div>
      )}
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
