package plugins_test

import (
	"fmt"
	"net/http"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/pkg/jsplugin"
	builtinplugins "github.com/QuantumNous/new-api/plugins"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestRealYuVideoKlingV4MappingAndDurationContract(t *testing.T) {
	source, err := builtinplugins.Source("realyu-video")
	require.NoError(t, err)
	plugin, err := jsplugin.NewRegistry().RegisterFactory(source, jsplugin.Options{Key: "realyu-video"})
	require.NoError(t, err)

	decode := func(t *testing.T, model string, body map[string]any) map[string]any {
		t.Helper()
		value, callErr := plugin.Engine.CallPath(t.Context(), "protocols", []string{"openai_video", "decodeRequest"}, map[string]any{
			"model": model,
			"body":  map[string]any{"kind": "json", "value": body},
		})
		require.NoError(t, callErr)
		encoded, marshalErr := common.Marshal(value)
		require.NoError(t, marshalErr)
		var decoded map[string]any
		require.NoError(t, common.Unmarshal(encoded, &decoded))
		return decoded
	}

	decoded := decode(t, "kling-v4.0", map[string]any{
		"model": "kling-v4.0", "prompt": "a cat", "size": "720x1280", "seconds": 5,
	})
	requestBody, ok := decoded["requestBody"].(map[string]any)
	require.True(t, ok)

	value, err := plugin.Engine.Call(t.Context(), "buildSubmitRequest", map[string]any{
		"baseUrl":       "https://gateway.example",
		"apiKey":        "test-key",
		"model":         "kling-v4.0",
		"upstreamModel": "1080=kling-video-v4-1080p|720=kling-video-v4-720p|default=kling-video-v4-1080p",
		"action":        decoded["action"],
		"requestBody":   requestBody,
	})
	require.NoError(t, err)
	encoded, err := common.Marshal(value)
	require.NoError(t, err)
	var submit map[string]any
	require.NoError(t, common.Unmarshal(encoded, &submit))
	assert.Equal(t, "https://gateway.example/v1/videos", submit["url"])
	submittedBody, ok := submit["body"].(map[string]any)
	require.True(t, ok)
	assert.Equal(t, "kling-video-v4-720p", submittedBody["model"])
	assert.Equal(t, "720p", submittedBody["resolution"])
	assert.Equal(t, float64(5), submittedBody["seconds"])

	for _, seconds := range []any{2, 31, "5.5"} {
		t.Run("reject duration "+toString(seconds), func(t *testing.T) {
			_, callErr := plugin.Engine.CallPath(t.Context(), "protocols", []string{"openai_video", "decodeRequest"}, map[string]any{
				"model": "kling-v4.0",
				"body":  map[string]any{"kind": "json", "value": map[string]any{"model": "kling-v4.0", "prompt": "a cat", "seconds": seconds}},
			})
			require.ErrorContains(t, callErr, "duration must be an integer from 3 to 30")
		})
	}
}

func TestRealYuVideoContentUsesNativeArtifactRouteThroughNewAPI(t *testing.T) {
	source, err := builtinplugins.Source("realyu-video")
	require.NoError(t, err)
	plugin, err := jsplugin.NewRegistry().RegisterFactory(source, jsplugin.Options{Key: "realyu-video"})
	require.NoError(t, err)

	value, err := plugin.Engine.Call(t.Context(), "buildContentRequest", map[string]any{
		"artifactKey":    "video",
		"baseUrl":        "https://gateway.example",
		"apiKey":         "gateway-key",
		"upstreamTaskId": "task_upstream",
		"upstream":       map[string]any{"kind": "new_api"},
		"clientRequest":  map[string]any{"method": http.MethodGet},
		"data":           map[string]any{"url": "https://signed.example/video.mp4"},
	})
	require.NoError(t, err)
	encoded, err := common.Marshal(value)
	require.NoError(t, err)
	var descriptor map[string]any
	require.NoError(t, common.Unmarshal(encoded, &descriptor))
	assert.Equal(t, "https://gateway.example/v1/tasks/task_upstream/artifacts/video/content", descriptor["url"])
	assert.Equal(t, "GET", descriptor["method"])
	assert.Equal(t, map[string]any{"Authorization": "Bearer gateway-key"}, descriptor["headers"])
}

func toString(value any) string {
	return fmt.Sprint(value)
}
