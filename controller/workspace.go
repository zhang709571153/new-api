package controller

import (
	"bytes"
	"errors"
	"io"
	"net/http"
	"strconv"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/middleware"
	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/service"
	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// Workspace management intentionally accepts live dashboard sessions only.
// Relay keys and legacy PATs cannot create invitations or retrieve credentials.
// Authentication uses an explicit Authorization header, never a cookie alone.
func WorkspaceSessionRequired(c *gin.Context) {
	if _, ok := middleware.GetSessionAuthIdentity(c); !ok {
		c.AbortWithStatusJSON(http.StatusForbidden, gin.H{"success": false, "message": "请登录网站后操作"})
		return
	}
	if c.GetHeader("Sec-Fetch-Site") == "cross-site" {
		c.AbortWithStatusJSON(http.StatusForbidden, gin.H{"success": false, "message": "不允许跨站请求"})
		return
	}
	// Read the small management payload before acting. Unused POST bodies
	// arriving after a Connection: close response can otherwise reset the
	// Windows TCP connection and hide a successful key/invite operation.
	if c.Request.Body != nil {
		payload, err := io.ReadAll(http.MaxBytesReader(c.Writer, c.Request.Body, 16<<10))
		_ = c.Request.Body.Close()
		if err != nil {
			c.AbortWithStatusJSON(http.StatusRequestEntityTooLarge, gin.H{"success": false, "message": "请求内容过大或无法读取"})
			return
		}
		c.Request.Body = io.NopCloser(bytes.NewReader(payload))
	}
	c.Header("Cache-Control", "no-store")
	c.Next()
}

func workspaceResult(c *gin.Context, result any, err error, action string, targetID int) {
	if action != "" {
		recordUserSecurityAudit(c, c.GetInt("id"), action, map[string]any{"success": err == nil, "target_user_id": targetID})
	}
	if err != nil {
		if errors.Is(err, model.ErrWorkspaceSeatsFull) {
			common.ApiErrorStatus(c, http.StatusConflict, common.NewMessage("Team seats are full"), gin.H{"code": "TEAM_SEATS_FULL"})
			return
		}
		message := "操作失败，请检查输入或刷新后重试"
		for _, expected := range []error{
			model.ErrWorkspaceAccess,
			model.ErrWorkspaceExists,
			model.ErrWorkspaceInvite,
			model.ErrWorkspaceNotMember,
			model.ErrWorkspaceOwnerStay,
		} {
			if errors.Is(err, expected) {
				message = expected.Error()
			}
		}
		if errors.Is(err, gorm.ErrRecordNotFound) {
			message = "尚未创建 API 密钥，或该记录已不存在"
		}
		// SQL errors may contain credentials. Never return or audit raw errors.
		common.ApiError(c, errors.New(message))
		return
	}
	common.ApiSuccess(c, result)
}

func GetWorkspace(c *gin.Context) {
	result, err := service.GetWorkspaceSummary(c.GetInt("id"))
	workspaceResult(c, result, err, "", 0)
}

func CreateWorkspaceKey(c *gin.Context) {
	token, err := model.GetWorkspaceKey(c.GetInt("id"), true)
	var result *service.WorkspaceKey
	if err == nil {
		result = &service.WorkspaceKey{ID: token.Id, MaskedKey: "sk-" + token.GetMaskedKey(), Status: token.Status}
	}
	workspaceResult(c, result, err, "workspace.key.create", c.GetInt("id"))
}

func RevealWorkspaceKey(c *gin.Context) {
	workspaceKeyAction(c, false)
}

func RotateWorkspaceKey(c *gin.Context) {
	workspaceKeyAction(c, true)
}

func workspaceKeyAction(c *gin.Context, rotate bool) {
	userID := c.GetInt("id")
	targetID := userID
	var token *model.Token
	var err error
	if c.Param("id") != "" {
		targetID, err = strconv.Atoi(c.Param("id"))
		if err == nil && targetID > 0 {
			token, err = model.GetOwnedWorkspaceMemberToken(userID, targetID)
		} else {
			err = model.ErrWorkspaceAccess
		}
	} else {
		token, err = model.GetWorkspaceKey(userID, false)
		if err == nil && token == nil {
			err = gorm.ErrRecordNotFound
		}
	}
	action := "workspace.key.reveal"
	if rotate {
		action = "workspace.key.rotate"
		if err == nil {
			err = model.RotateWorkspaceToken(token)
		}
	}
	var result any
	if err == nil {
		result = gin.H{"api_key": model.WorkspaceKeyText(token)}
	}
	workspaceResult(c, result, err, action, targetID)
}

func CreateWorkspaceTeam(c *gin.Context) {
	var request struct {
		Name string `json:"name"`
	}
	if err := common.DecodeJson(c.Request.Body, &request); err != nil {
		workspaceResult(c, nil, err, "workspace.team.create", c.GetInt("id"))
		return
	}
	result, err := service.CreateWorkspaceTeam(c.GetInt("id"), request.Name)
	workspaceResult(c, result, err, "workspace.team.create", c.GetInt("id"))
}

func GetWorkspaceTeam(c *gin.Context) {
	result, err := service.GetWorkspaceTeamView(c.GetInt("id"), 0)
	workspaceResult(c, result, err, "", 0)
}

func GetWorkspaceInvite(c *gin.Context) {
	result, err := model.GetWorkspaceInvite(c.GetInt("id"))
	workspaceResult(c, result, err, "", 0)
}

func CreateWorkspaceInvite(c *gin.Context) {
	code, expiresAt, err := model.CreateWorkspaceInvite(c.GetInt("id"))
	workspaceResult(c, gin.H{"code": code, "expires_at": expiresAt}, err, "workspace.team.invite", 0)
}

func JoinWorkspaceTeam(c *gin.Context) {
	var request struct {
		Code string `json:"code"`
	}
	if err := common.DecodeJson(c.Request.Body, &request); err != nil {
		workspaceResult(c, nil, err, "workspace.team.join", c.GetInt("id"))
		return
	}
	err := model.JoinWorkspaceTeam(c.GetInt("id"), request.Code)
	if errors.Is(err, model.ErrWorkspaceExists) {
		recordUserSecurityAudit(c, c.GetInt("id"), "workspace.team.join", map[string]any{"success": false, "target_user_id": c.GetInt("id")})
		common.ApiErrorStatus(c, http.StatusConflict, err)
		return
	}
	workspaceResult(c, nil, err, "workspace.team.join", c.GetInt("id"))
}

func UpdateWorkspaceMember(c *gin.Context) {
	memberID, err := strconv.Atoi(c.Param("id"))
	if err != nil || memberID <= 0 {
		workspaceResult(c, nil, model.ErrWorkspaceAccess, "workspace.member.update", memberID)
		return
	}
	var request service.WorkspaceMemberUpdate
	if err = common.DecodeJson(c.Request.Body, &request); err == nil {
		err = service.UpdateWorkspaceMember(c.GetInt("id"), memberID, request)
	}
	workspaceResult(c, nil, err, "workspace.member.update", memberID)
}

func RemoveWorkspaceMember(c *gin.Context) {
	memberID, err := strconv.Atoi(c.Param("id"))
	if err != nil || memberID <= 0 {
		workspaceResult(c, nil, model.ErrWorkspaceAccess, "workspace.member.remove", memberID)
		return
	}
	err = model.RemoveWorkspaceMember(c.GetInt("id"), memberID)
	workspaceResult(c, nil, err, "workspace.member.remove", memberID)
}

func LeaveWorkspaceTeam(c *gin.Context) {
	userID := c.GetInt("id")
	err := model.LeaveWorkspaceTeam(userID)
	workspaceResult(c, nil, err, "workspace.team.leave", userID)
}

func GetWorkspaceUsage(c *gin.Context) {
	userID := c.GetInt("id")
	member, _, err := model.FindWorkspaceMembership(userID)
	if err != nil {
		workspaceResult(c, nil, err, "", 0)
		return
	}
	tokenID := 0
	if member != nil {
		tokenID = member.TokenID
	}
	logs, total, err := model.GetWorkspaceUsageLogs(tokenID, userID)
	items := []gin.H{}
	for _, log := range logs {
		items = append(items, gin.H{"id": log.Id, "created_at": log.CreatedAt, "model_name": log.ModelName, "prompt_tokens": log.PromptTokens, "completion_tokens": log.CompletionTokens, "cost_usd": float64(log.Quota) / common.QuotaPerUnit})
	}
	workspaceResult(c, gin.H{"items": items, "total": total}, err, "", 0)
}

func GetSupplierWorkspaces(c *gin.Context) {
	var teams []model.WorkspaceTeam
	if err := model.DB.Order("id").Find(&teams).Error; err != nil {
		workspaceResult(c, nil, err, "", 0)
		return
	}
	results := []*service.WorkspaceTeamView{}
	for _, team := range teams {
		result, err := service.GetWorkspaceTeamView(c.GetInt("id"), team.ID)
		if err != nil {
			workspaceResult(c, nil, err, "", 0)
			return
		}
		results = append(results, result)
	}
	workspaceResult(c, gin.H{"teams": results}, nil, "", 0)
}
