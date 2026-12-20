package controller

import (
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
)

func TestRegistrationSiteFromRequest(t *testing.T) {
	tests := []struct {
		name string
		host string
		want string
	}{
		{name: "main host strips port", host: "main.example:443", want: "main.example"},
		{name: "iplk host", host: "iplk.example", want: "iplk.example"},
		{name: "trailing dns dot", host: "mirror.example.", want: "mirror.example"},
		{name: "empty host", host: "", want: ""},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			req := httptest.NewRequest("POST", "https://main.example/api/register", nil)
			req.Host = tt.host
			ctx, _ := gin.CreateTestContext(httptest.NewRecorder())
			ctx.Request = req
			got := registrationSiteFromRequest(ctx)
			if got != tt.want {
				t.Fatalf("registrationSiteFromRequest(%q) = %q, want %q", tt.host, got, tt.want)
			}
		})
	}
}

func TestRegistrationSiteIgnoresForwardedHost(t *testing.T) {
	req := httptest.NewRequest("POST", "https://main.example/api/register", nil)
	req.Host = "main.example"
	req.Header.Set("X-Forwarded-Host", "iplk.example")
	ctx, _ := gin.CreateTestContext(httptest.NewRecorder())
	ctx.Request = req
	if got := registrationSiteFromRequest(ctx); got != "main.example" {
		t.Fatalf("registrationSiteFromRequest used forwarded host: got %q", got)
	}
}

func TestPricingSiteFromRegistrationSite(t *testing.T) {
	for _, tt := range []struct {
		registrationSite string
		want             string
	}{
		{registrationSite: "iplk.realyu.fun", want: "iplk"},
		{registrationSite: "iplk-api.realyu.fun", want: "iplk"},
		{registrationSite: "mirror.realyu.fun", want: "main"},
		{registrationSite: "", want: "main"},
	} {
		t.Run(tt.registrationSite, func(t *testing.T) {
			if got := pricingSiteFromRegistrationSite(tt.registrationSite); got != tt.want {
				t.Fatalf("pricingSiteFromRegistrationSite(%q) = %q, want %q", tt.registrationSite, got, tt.want)
			}
		})
	}
}

func TestNormalizePricingSite(t *testing.T) {
	got, err := normalizePricingSite(" IPLK ")
	if err != nil || got != "iplk" {
		t.Fatalf("normalizePricingSite returned %q, %v", got, err)
	}
	if _, err := normalizePricingSite("bad site"); err == nil {
		t.Fatal("normalizePricingSite accepted a space")
	}
}
