package middleware

import (
	"context"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
)

func TestAvailabilityRejectsNewRequestsButLetsActiveRequestFinish(t *testing.T) {
	gin.SetMode(gin.TestMode)
	a := NewAvailability("secret", "test", "blue", "slave", nil)
	r := gin.New()
	r.Use(a.Middleware())
	a.Register(r)
	started := make(chan struct{})
	release := make(chan struct{})
	r.GET("/slow", func(c *gin.Context) {
		close(started)
		<-release
		c.Status(http.StatusOK)
	})

	var wg sync.WaitGroup
	wg.Add(1)
	go func() {
		defer wg.Done()
		w := httptest.NewRecorder()
		r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/slow", nil))
		if w.Code != http.StatusOK {
			t.Errorf("active request status = %d", w.Code)
		}
	}()
	<-started
	if got := a.ActiveRequests(); got != 1 {
		t.Fatalf("active requests = %d, want 1", got)
	}

	a.BeginDrain()
	blocked := httptest.NewRecorder()
	r.ServeHTTP(blocked, httptest.NewRequest(http.MethodGet, "/slow", nil))
	if blocked.Code != http.StatusServiceUnavailable {
		t.Fatalf("draining request status = %d, want 503", blocked.Code)
	}
	close(release)
	wg.Wait()
	if got := a.ActiveRequests(); got != 0 {
		t.Fatalf("active requests after finish = %d, want 0", got)
	}
}

func TestAvailabilityControlTokenAndReady(t *testing.T) {
	gin.SetMode(gin.TestMode)
	a := NewAvailability("secret", "v1", "green", "slave", func() error { return nil })
	r := gin.New()
	r.Use(a.Middleware())
	a.Register(r)

	ready := httptest.NewRecorder()
	r.ServeHTTP(ready, httptest.NewRequest(http.MethodGet, "/_internal/ready", nil))
	if ready.Code != http.StatusOK {
		t.Fatalf("ready status = %d", ready.Code)
	}

	unauthorized := httptest.NewRecorder()
	r.ServeHTTP(unauthorized, httptest.NewRequest(http.MethodPost, "/_internal/drain", nil))
	if unauthorized.Code != http.StatusUnauthorized {
		t.Fatalf("unauthorized drain status = %d", unauthorized.Code)
	}

	drain := httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodPost, "/_internal/drain", nil)
	req.Header.Set("X-Drain-Token", "secret")
	r.ServeHTTP(drain, req)
	if drain.Code != http.StatusAccepted {
		t.Fatalf("drain status = %d", drain.Code)
	}

	readyAfter := httptest.NewRecorder()
	r.ServeHTTP(readyAfter, httptest.NewRequest(http.MethodGet, "/_internal/ready", nil))
	if readyAfter.Code != http.StatusServiceUnavailable {
		t.Fatalf("ready while draining = %d", readyAfter.Code)
	}

	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if err := a.WaitForIdle(ctx); err != nil {
		t.Fatalf("wait for idle = %v", err)
	}
}
