package controller

import (
	"flag"
	"net/http"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/constant"
	perfmetrics "github.com/QuantumNous/new-api/pkg/perf_metrics"
	"github.com/QuantumNous/new-api/service"
	"github.com/QuantumNous/new-api/setting/ratio_setting"

	"github.com/gin-gonic/gin"
	"github.com/samber/lo"
	"golang.org/x/sync/singleflight"
)

const perfMetricsHTTPResultCacheTTL = 15 * time.Second

type perfMetricsCachedEntry struct {
	value     any
	expiresAt time.Time
}

var (
	perfMetricsResultCache sync.Map
	perfMetricsResultSF    singleflight.Group
)

func shouldUsePerfMetricsHTTPCache() bool {
	return flag.Lookup("test.v") == nil
}

func buildPerfMetricsCacheKey(prefix string, hours int, groups []string, extra ...string) string {
	sortedGroups := append([]string(nil), groups...)
	sort.Strings(sortedGroups)
	var b strings.Builder
	b.WriteString(prefix)
	b.WriteByte('|')
	b.WriteString(strconv.Itoa(hours))
	b.WriteByte('|')
	b.WriteString(strings.Join(sortedGroups, ","))
	for _, item := range extra {
		b.WriteByte('|')
		b.WriteString(item)
	}
	return b.String()
}

func getOrLoadPerfMetricsCached[T any](cacheKey string, loader func() (T, error)) (T, error) {
	if !shouldUsePerfMetricsHTTPCache() {
		return loader()
	}
	now := time.Now()
	if raw, ok := perfMetricsResultCache.Load(cacheKey); ok {
		if entry, valid := raw.(perfMetricsCachedEntry); valid && now.Before(entry.expiresAt) {
			if typed, ok := entry.value.(T); ok {
				return typed, nil
			}
		}
	}
	val, err, _ := perfMetricsResultSF.Do(cacheKey, func() (any, error) {
		nowInner := time.Now()
		if raw, ok := perfMetricsResultCache.Load(cacheKey); ok {
			if entry, valid := raw.(perfMetricsCachedEntry); valid && nowInner.Before(entry.expiresAt) {
				return entry.value, nil
			}
		}
		res, loadErr := loader()
		if loadErr != nil {
			return nil, loadErr
		}
		perfMetricsResultCache.Store(cacheKey, perfMetricsCachedEntry{
			value:     res,
			expiresAt: time.Now().Add(perfMetricsHTTPResultCacheTTL),
		})
		return res, nil
	})
	if err != nil {
		var zero T
		return zero, err
	}
	return val.(T), nil
}

func usablePerfMetricGroups(c *gin.Context) []string {
	userGroup := common.GetContextKeyString(c, constant.ContextKeyUserGroup)
	usableGroups := service.GetUserUsableGroups(userGroup)
	// A non-nil empty list restricts the metrics query to zero groups.
	groups := make([]string, 0, len(usableGroups))
	for group := range usableGroups {
		if group == "auto" || ratio_setting.ContainsGroupRatio(group) {
			groups = append(groups, group)
		}
	}
	return groups
}

func GetPerfMetricsSummary(c *gin.Context) {
	getPerfMetricsSummary(c, usablePerfMetricGroups(c))
}

func GetDashboardPerfMetricsSummary(c *gin.Context) {
	getPerfMetricsSummary(c, append(lo.Keys(ratio_setting.GetGroupRatioCopy()), "auto"))
}

func getPerfMetricsSummary(c *gin.Context, groups []string) {
	hours := 24
	if rawHours := c.Query("hours"); rawHours != "" {
		if parsed, err := strconv.Atoi(rawHours); err == nil {
			hours = parsed
		}
	}

	recentModels := c.QueryArray("recent_model")
	if len(recentModels) > perfmetrics.MaxRecentModels {
		common.ApiErrorStatus(c, http.StatusBadRequest, common.NewMessage("Invalid parameters"))
		return
	}
	sortedRecent := append([]string(nil), recentModels...)
	sort.Strings(sortedRecent)
	cacheKey := buildPerfMetricsCacheKey("summary", hours, groups, strings.Join(sortedRecent, ","))
	result, err := getOrLoadPerfMetricsCached(cacheKey, func() (perfmetrics.SummaryAllResult, error) {
		return perfmetrics.QuerySummaryAll(hours, groups, recentModels...)
	})
	if err != nil {
		common.ApiErrorStatus(c, http.StatusInternalServerError, err)
		return
	}

	c.JSON(http.StatusOK, gin.H{
		"success": true,
		"data":    result,
	})
}

func GetPerfMetrics(c *gin.Context) {
	modelName := c.Query("model")
	if modelName == "" {
		c.JSON(http.StatusBadRequest, gin.H{
			"success": false,
			"message": "model is required",
		})
		return
	}

	hours := 24
	if rawHours := c.Query("hours"); rawHours != "" {
		if parsed, err := strconv.Atoi(rawHours); err == nil {
			hours = parsed
		}
	}

	allowedGroups := usablePerfMetricGroups(c)
	groupParam := c.Query("group")
	cacheKey := buildPerfMetricsCacheKey("detail", hours, allowedGroups, modelName, groupParam)
	result, err := getOrLoadPerfMetricsCached(cacheKey, func() (perfmetrics.QueryResult, error) {
		return perfmetrics.Query(perfmetrics.QueryParams{
			Model:         modelName,
			Group:         groupParam,
			Hours:         hours,
			AllowedGroups: allowedGroups,
		})
	})
	if err != nil {
		common.ApiErrorStatus(c, http.StatusInternalServerError, err)
		return
	}

	c.JSON(http.StatusOK, gin.H{
		"success": true,
		"data":    result,
	})
}
