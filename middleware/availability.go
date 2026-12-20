package middleware

import (
	"context"
	"crypto/subtle"
	"net/http"
	"strings"
	"sync/atomic"
	"time"

	"github.com/gin-gonic/gin"
)

// Availability coordinates proxy health checks and graceful blue/green drains.
// It deliberately keeps the state in-process. The proxy owns traffic selection,
// while each backend instance reports only its own readiness and active work.
type Availability struct {
	draining     atomic.Bool
	active       atomic.Int64
	controlToken string
	version      string
	nodeName     string
	nodeType     string
	readyCheck   func() error
}

func NewAvailability(controlToken, version, nodeName, nodeType string, readyCheck func() error) *Availability {
	return &Availability{
		controlToken: strings.TrimSpace(controlToken),
		version:      version,
		nodeName:     nodeName,
		nodeType:     nodeType,
		readyCheck:   readyCheck,
	}
}

// Middleware rejects new application requests after drain starts and lets
// requests already in the handler finish. Internal control endpoints remain
// available so an operator can inspect the instance while it drains.
func (a *Availability) Middleware() gin.HandlerFunc {
	return func(c *gin.Context) {
		if strings.HasPrefix(c.Request.URL.Path, "/_internal/") {
			c.Next()
			return
		}
		if a.draining.Load() {
			c.Header("Retry-After", "5")
			c.AbortWithStatusJSON(http.StatusServiceUnavailable, gin.H{
				"success": false,
				"error":   "instance is draining",
			})
			return
		}
		a.active.Add(1)
		defer a.active.Add(-1)
		c.Next()
	}
}

func (a *Availability) Register(router *gin.Engine) {
	group := router.Group("/_internal")
	group.GET("/live", a.live)
	group.GET("/ready", a.ready)
	group.GET("/status", a.status)
	group.POST("/drain", a.requireControlToken, a.startDrain)
	group.DELETE("/drain", a.requireControlToken, a.stopDrain)
}

func (a *Availability) live(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{"live": true})
}

func (a *Availability) ready(c *gin.Context) {
	if a.draining.Load() {
		c.JSON(http.StatusServiceUnavailable, a.snapshot(false))
		return
	}
	if a.readyCheck != nil {
		if err := a.readyCheck(); err != nil {
			c.JSON(http.StatusServiceUnavailable, gin.H{
				"ready": false,
				"error": "dependency check failed",
			})
			return
		}
	}
	c.JSON(http.StatusOK, a.snapshot(true))
}

func (a *Availability) status(c *gin.Context) {
	c.JSON(http.StatusOK, a.snapshot(!a.draining.Load()))
}

func (a *Availability) requireControlToken(c *gin.Context) {
	if a.controlToken == "" {
		c.AbortWithStatusJSON(http.StatusForbidden, gin.H{"error": "drain control is disabled"})
		return
	}
	token := strings.TrimSpace(c.GetHeader("X-Drain-Token"))
	if token == "" {
		auth := strings.TrimSpace(c.GetHeader("Authorization"))
		if strings.HasPrefix(strings.ToLower(auth), "bearer ") {
			token = strings.TrimSpace(auth[len("bearer "):])
		}
	}
	if subtle.ConstantTimeCompare([]byte(token), []byte(a.controlToken)) != 1 {
		c.AbortWithStatusJSON(http.StatusUnauthorized, gin.H{"error": "invalid drain control token"})
		return
	}
	c.Next()
}

func (a *Availability) startDrain(c *gin.Context) {
	a.draining.Store(true)
	c.JSON(http.StatusAccepted, a.snapshot(false))
}

func (a *Availability) stopDrain(c *gin.Context) {
	a.draining.Store(false)
	c.JSON(http.StatusOK, a.snapshot(true))
}

func (a *Availability) snapshot(ready bool) gin.H {
	return gin.H{
		"ready":           ready,
		"draining":        a.draining.Load(),
		"active_requests": a.active.Load(),
		"version":         a.version,
		"node":            a.nodeName,
		"node_type":       a.nodeType,
	}
}

func (a *Availability) BeginDrain() {
	a.draining.Store(true)
}

func (a *Availability) ActiveRequests() int64 {
	return a.active.Load()
}

func (a *Availability) WaitForIdle(ctx context.Context) error {
	ticker := time.NewTicker(25 * time.Millisecond)
	defer ticker.Stop()
	for {
		if a.active.Load() == 0 {
			return nil
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-ticker.C:
		}
	}
}
