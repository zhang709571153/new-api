package router

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"net/http"
	"net/http/httptest"
	"os"
	"regexp"
	"testing"
	"testing/fstest"

	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestClientDownloadPreservesRangesAndLengthWithCompressionRequested(t *testing.T) {
	router := gin.New()
	handler := clientDownloadHandler(fstest.MapFS{
		"runtime/client.tar.gz": &fstest.MapFile{Data: []byte("0123456789")},
	})
	router.GET("/downloads/realyu/*file", handler)
	router.HEAD("/downloads/realyu/*file", handler)
	for _, method := range []string{http.MethodGet, http.MethodHead} {
		request := httptest.NewRequest(method, "/downloads/realyu/runtime/client.tar.gz?v=fixture", nil)
		request.Header.Set("Accept-Encoding", "gzip, br")
		if method == http.MethodGet {
			request.Header.Set("Range", "bytes=3-6")
		}
		response := httptest.NewRecorder()
		router.ServeHTTP(response, request)
		require.Empty(t, response.Header().Get("Content-Encoding"))
		require.Contains(t, response.Header().Get("Cache-Control"), "no-transform")
		assert.Equal(t, "application/octet-stream", response.Header().Get("Content-Type"))
		if method == http.MethodGet {
			require.Equal(t, http.StatusPartialContent, response.Code)
			require.Equal(t, "3456", response.Body.String())
			require.Equal(t, "4", response.Header().Get("Content-Length"))
			require.Equal(t, "bytes 3-6/10", response.Header().Get("Content-Range"))
		} else {
			require.Equal(t, "10", response.Header().Get("Content-Length"))
			require.Empty(t, response.Body.String())
		}
	}
}

func TestClientDownloadDoesNotCacheMutableScriptsOrReturnHTMLForMissingAssets(t *testing.T) {
	router := gin.New()
	router.GET("/downloads/realyu/*file", clientDownloadHandler(fstest.MapFS{
		"setup.sh": &fstest.MapFile{Data: []byte("#!/bin/sh\necho ready\n")},
	}))
	for _, path := range []string{"setup.sh", "missing.sh", "../private", ""} {
		response := httptest.NewRecorder()
		router.ServeHTTP(response, httptest.NewRequest(http.MethodGet, "/downloads/realyu/"+path, nil))
		if path == "setup.sh" {
			require.Equal(t, http.StatusOK, response.Code)
			require.Contains(t, response.Header().Get("Cache-Control"), "no-store")
			assert.Equal(t, "text/plain; charset=utf-8", response.Header().Get("Content-Type"))
		} else {
			require.Equal(t, http.StatusNotFound, response.Code)
			require.NotContains(t, response.Body.String(), "<html")
		}
	}
}

func TestClientDownloadServesBundledClientSetupScriptsWithDeterministicContentTypes(t *testing.T) {
	gin.SetMode(gin.TestMode)
	assets := os.DirFS("../web/public/downloads/realyu")
	router := gin.New()
	handler := clientDownloadHandler(assets)
	router.GET("/downloads/realyu/*file", handler)
	router.HEAD("/downloads/realyu/*file", handler)

	cases := []struct {
		file            string
		wantContentType string
		mustContain     string
		mustNotContain  string
	}{
		{
			file:            "setup.ps1",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "windows-client.json",
			mustNotContain:  "workbuddy",
		},
		{
			file:            "setup.sh",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "setup.py",
			mustNotContain:  "workbuddy",
		},
		{
			file:            "setup.py",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "model_providers.realyu",
			mustNotContain:  "workbuddy",
		},
		{
			file:            "setup-claude.ps1",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "ANTHROPIC_BASE_URL",
		},
		{
			file:            "setup-claude.sh",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "ANTHROPIC_AUTH_TOKEN",
		},
		{
			file:            "claude-settings.json",
			wantContentType: "application/json; charset=utf-8",
			mustContain:     "\"inferenceProvider\": \"gateway\"",
		},
		{
			file:            "setup-antigravity.ps1",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "AGY_LLM_GATEWAY_URL",
		},
		{
			file:            "setup-antigravity.sh",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "AGY_LLM_GATEWAY_WIRE_PROTOCOL",
		},
		{
			file:            "setup-workbuddy.ps1",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "Install-RealyuWorkBuddy",
			mustNotContain:  ".codex",
		},
		{
			file:            "setup-workbuddy.sh",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "setup-workbuddy.py",
			mustNotContain:  ".codex",
		},
		{
			file:            "setup-workbuddy.py",
			wantContentType: "text/plain; charset=utf-8",
			mustContain:     "/api/usage/token/",
			mustNotContain:  ".codex",
		},
		{
			file:            "windows-client.json",
			wantContentType: "application/json; charset=utf-8",
			mustContain:     "realyu-client.exe",
		},
	}

	keyLiteralPattern := regexp.MustCompile(`sk-[A-Za-z0-9_-]{16,}`)
	bodies := make(map[string][]byte, len(cases))

	for _, tc := range cases {
		t.Run(tc.file, func(t *testing.T) {
			response := httptest.NewRecorder()
			router.ServeHTTP(response, httptest.NewRequest(http.MethodGet, "/downloads/realyu/"+tc.file, nil))
			require.Equal(t, http.StatusOK, response.Code)
			assert.Equal(t, tc.wantContentType, response.Header().Get("Content-Type"))
			assert.Equal(t, "no-store, no-transform", response.Header().Get("Cache-Control"))

			body := response.Body.String()
			require.NotEmpty(t, body)
			assert.Contains(t, body, tc.mustContain)
			if tc.mustNotContain != "" {
				assert.NotContains(t, body, tc.mustNotContain)
			}
			assert.False(t, keyLiteralPattern.MatchString(body), "must not contain hardcoded API keys")
			bodies[tc.file] = append([]byte(nil), response.Body.Bytes()...)

			headResponse := httptest.NewRecorder()
			router.ServeHTTP(headResponse, httptest.NewRequest(http.MethodHead, "/downloads/realyu/"+tc.file, nil))
			require.Equal(t, http.StatusOK, headResponse.Code)
			assert.Equal(t, tc.wantContentType, headResponse.Header().Get("Content-Type"))
			assert.Empty(t, headResponse.Body.String())
		})
	}

	normalizedPy := bytes.ReplaceAll(bodies["setup-workbuddy.py"], []byte("\r\n"), []byte("\n"))
	sum := sha256.Sum256(normalizedPy)
	expectedDigest := hex.EncodeToString(sum[:])
	assert.Contains(t, string(bodies["setup-workbuddy.sh"]), "realyu_setup_digest='"+expectedDigest+"'")
}
