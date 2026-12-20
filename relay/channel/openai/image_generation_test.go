package openai

import (
	"testing"

	relaycommon "github.com/QuantumNous/new-api/relay/common"
	relayconstant "github.com/QuantumNous/new-api/relay/constant"
	"github.com/QuantumNous/new-api/relaykit/dto"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestConvertImageRequestFiltersLegacyResponseFormatForGPTImage2(t *testing.T) {
	info := &relaycommon.RelayInfo{
		RelayMode:       relayconstant.RelayModeImagesGenerations,
		OriginModelName: "gpt-image-2",
		ChannelMeta:     &relaycommon.ChannelMeta{UpstreamModelName: "gpt-image-2.6-sunburst"},
	}
	converted, err := (&Adaptor{}).ConvertImageRequest(nil, info, dto.ImageRequest{
		Model: "gpt-image-2.6-sunburst", Prompt: "a cat", ResponseFormat: "url",
	})
	require.NoError(t, err)
	body, ok := converted.(dto.ImageRequest)
	require.True(t, ok)
	assert.Empty(t, body.ResponseFormat)
}

func TestConvertImageRequestPreservesResponseFormatForLegacyCompatibleModel(t *testing.T) {
	info := &relaycommon.RelayInfo{
		RelayMode:       relayconstant.RelayModeImagesGenerations,
		OriginModelName: "gpt-image-1",
		ChannelMeta:     &relaycommon.ChannelMeta{UpstreamModelName: "gpt-image-1"},
	}
	converted, err := (&Adaptor{}).ConvertImageRequest(nil, info, dto.ImageRequest{
		Model: "gpt-image-1", Prompt: "a cat", ResponseFormat: "b64_json",
	})
	require.NoError(t, err)
	body, ok := converted.(dto.ImageRequest)
	require.True(t, ok)
	assert.Equal(t, "b64_json", body.ResponseFormat)
}
